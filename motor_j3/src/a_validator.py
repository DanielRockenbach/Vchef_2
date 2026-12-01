"""Adapter for the official, unchanged A J2 C-SEG validator."""
from __future__ import annotations
from pathlib import Path
import sys
from typing import Callable


def make_j2_seg_validator(a_code_dir: str | Path, label_map_csv: str | Path) -> Callable:
    # Read-only J2 validator from A. A must still confirm consuming the new
    # normalized image_path in A5 before the J3 *real* integration.
    a_code = Path(a_code_dir).resolve()
    if not (a_code / 'validar_cseg.py').is_file():
        raise FileNotFoundError('Validador original de A nao encontrado.')
    if str(a_code) not in sys.path:
        sys.path.insert(0, str(a_code))
    from cseg_export import carregar_label_map
    from validar_cseg import validar_cseg
    labels = carregar_label_map(label_map_csv)
    return lambda cs, raiz, ci: validar_cseg(cs, raiz, labels, ci)
