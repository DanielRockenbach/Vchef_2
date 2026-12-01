"""Read-only adapter to the *corrected*, approved B4 notebook.

This module does NOT recalculate nutrient tables, infer a mass, edit B4, or
pretend that a synthetic fixture represents a real human confirmation.
Only allowlisted function definitions are compiled from the SHA-pinned B4
notebook and supplied with the approved B3 catalog and B4 class mapping.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from hashlib import sha256
from math import fsum, isfinite
from pathlib import Path
import json

import numpy as np
import pandas as pd

B4_NOTEBOOK_SHA256 = '41b65a87a1227c53355ec088105ce03cc183a036a44ed83f8141e5437e3786d2'
TACO_J1_SHA256 = '051dbe7ef764b606fd4ebd8af626fdb1ff11387c02b2a12313b1d0c5f19489a8'
B4_CLASS_MAP_SHA256 = 'd19d648a99a03bd4adb3f4549b953a440c2b23d99d18c285a0eced361c95a0ef'
FUNCTIONS = (
    'numero_valido', 'massa_g_valida', 'template_c_review',
    'aplicar_revisoes', 'valor_por_100g', 'registro_c_nutri',
    'calcular_item', 'validar_c_global', 'calcular_refeicao',
)


def _read_checked(path: Path, expected_hash: str) -> bytes:
    contents = path.read_bytes()
    actual = sha256(contents).hexdigest()
    if actual != expected_hash:
        raise ValueError(f'Arquivo de dependencia B4 diferente do aprovado: {path.name}; sha256={actual}')
    return contents


@dataclass
class B4Bridge:
    """Exact approved B4 functions, loaded from the immutable source notebook."""
    namespace: dict

    @classmethod
    def load(cls, dependencies_dir: str | Path) -> 'B4Bridge':
        folder = Path(dependencies_dir)
        notebook = json.loads(_read_checked(
            folder / 'B4_corrigido_nao_executado.ipynb', B4_NOTEBOOK_SHA256
        ))
        catalog_bytes = _read_checked(folder / 'B3_catalogo_TACO_revisado.csv', TACO_J1_SHA256)
        map_bytes = _read_checked(folder / 'class_to_food_map.csv', B4_CLASS_MAP_SHA256)

        from io import BytesIO
        catalog = pd.read_csv(BytesIO(catalog_bytes), dtype={
            'food_id': 'string', 'preparation_id': 'string',
            'source_record_id': 'string', 'mapping_status': 'string',
        })
        options = pd.read_csv(BytesIO(map_bytes), dtype={
            'source_record_id': 'string', 'food_id': 'string',
            'preparation_id': 'string', 'mapping_status': 'string',
        })
        for column in ('kcal_100g', 'protein_g_100g', 'carbs_g_100g', 'fat_g_100g'):
            catalog[column] = pd.to_numeric(catalog[column], errors='coerce')
        options['class_id'] = pd.to_numeric(options['class_id'], errors='raise').astype(int)
        if (len(catalog) != 597 or not catalog.source_record_id.is_unique or
            len(options) != 148 or set(options.class_id) != set(range(104)) or
            int(options.mapping_status.eq('verified').sum()) != 34):
            raise ValueError('Estrutura do catalogo/mapa B4 nao corresponde a versao aprovada.')

        env = {
            '__builtins__': __builtins__, 'np': np, 'pd': pd,
            'isfinite': isfinite, 'fsum': fsum,
            'catalogo': catalog, 'class_to_food_map': options,
            'POR_REGISTRO_TACO': catalog.set_index('source_record_id', drop=False),
            'CAMPOS_SAIDA': {
                'kcal_100g': 'kcal', 'protein_g_100g': 'protein_g',
                'carbs_g_100g': 'carbs_g', 'fat_g_100g': 'fat_g',
            },
            'MAX_MASSA_G': 1_000_000_000.0,
            'SHA_TACO_J1': TACO_J1_SHA256,
        }
        definitions = {}
        for cell in notebook['cells']:
            if cell['cell_type'] != 'code':
                continue
            module = ast.parse(''.join(cell['source']))
            for item in module.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name in FUNCTIONS:
                    if item.name in definitions:
                        raise ValueError(f'Definicao B4 duplicada: {item.name}')
                    if item.decorator_list:
                        raise ValueError(f'Definicao B4 com decorador inesperado: {item.name}')
                    definitions[item.name] = item
        missing = set(FUNCTIONS) - set(definitions)
        if missing:
            raise ValueError(f'Funcoes B4 ausentes: {sorted(missing)}')
        # Compile *only* named function definitions: notebook setup/demos/tests
        # never run during B6.  The SHA ensures the source has not changed.
        module = ast.Module(body=[definitions[name] for name in FUNCTIONS], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(folder / 'B4_corrigido_nao_executado.ipynb'), 'exec'), env)
        return cls(env)

    def create_review(self, c_seg: dict, choices: list[dict], excluded: list[str] | None = None) -> list[dict]:
        return self.namespace['aplicar_revisoes'](
            c_seg, self.namespace['catalogo'], choices,
            [] if excluded is None else excluded,
            self.namespace['class_to_food_map'],
        )

    def calculate_meal(self, c_seg: dict, reviews: list[dict], global_prediction: dict | None = None) -> dict:
        return self.namespace['calcular_refeicao'](c_seg, reviews, global_prediction)

    def validate_global(self, global_prediction: dict | None, image_id: str) -> tuple[dict | None, list[str]]:
        return self.namespace['validar_c_global'](global_prediction, image_id)
