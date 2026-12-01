from pathlib import Path
from hashlib import sha256
import secrets

from flask import Flask, abort, redirect, request, send_from_directory

from app.config import configuracao_local
from app.models.conexao import db, fechar_conexao, inicializar


def create_app(config=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(configuracao_local())
    if config is not None:
        app.config.from_mapping(config)
    if config is None or "SESSION_COOKIE_NAME" not in config:
        banco = Path(app.config["DATABASE"]).resolve()
        identificador = sha256(str(banco).encode()).hexdigest()[:16]
        app.config["SESSION_COOKIE_NAME"] = f"vchef_{identificador}"

    from app.controllers.analise_nutricional_controller import bp as analise_nutricional_bp
    from app.controllers.auth_controller import auth_bp, erro, login_manager, proteger_escrita
    from app.controllers.chat_controller import chat_bp
    from app.controllers.despensa_controller import despensa_bp
    from app.controllers.imagem_receita_controller import imagem_receita_bp
    from app.controllers.preferencias_controller import preferencias_bp
    from app.controllers.receitas_salvas_controller import receitas_salvas_bp
    from app.models.usuario import preparar_conta_demo
    from app.models.chat import interromper_orfas

    inicializar(app.config["DATABASE"])
    app.teardown_appcontext(fechar_conexao)
    login_manager.init_app(app)
    app.before_request(proteger_escrita)
    app.register_blueprint(auth_bp)
    app.register_blueprint(analise_nutricional_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(despensa_bp)
    app.register_blueprint(preferencias_bp)
    app.register_blueprint(receitas_salvas_bp)
    app.register_blueprint(imagem_receita_bp)

    with app.app_context():
        if not app.secret_key:
            conexao = db.get_conexao()
            with conexao:
                conexao.execute("INSERT OR IGNORE INTO configuracao_local VALUES ('session_key', ?)",
                               (secrets.token_hex(32),))
                app.secret_key = conexao.execute(
                    "SELECT valor FROM configuracao_local WHERE chave = 'session_key'"
                ).fetchone()[0]
        interromper_orfas()
        if app.config["DEMO_MODE"]:
            preparar_conta_demo(app.config["DEMO_EMAIL"], app.config["DEMO_PASSWORD"])

    dist = Path(app.config["FRONTEND_DIST"])

    @app.get("/assets/<path:nome>")
    def arquivos_frontend(nome):
        return send_from_directory(dist / "assets", nome)

    @app.get("/static/img/<path:nome>")
    def imagens_estaticas(nome):
        return send_from_directory(Path(app.root_path) / "static" / "img", nome)

    @app.get("/legado")
    def legado():
        return redirect("/chat")

    @app.get("/")
    @app.get("/login")
    @app.get("/chat")
    @app.get("/conversas/<id_conversa>")
    @app.get("/despensa")
    @app.get("/observacoes")
    @app.get("/receitas-salvas")
    @app.get("/configuracoes")
    @app.get("/analise-nutricional")
    def frontend(id_conversa=None):
        if not (dist / "index.html").is_file():
            abort(503, description="Compile a interface com npm run build na pasta frontend.")
        return send_from_directory(dist, "index.html")

    @app.errorhandler(404)
    def pagina_ausente(erro_http):
        if request.path == "/api" or request.path.startswith("/api/"):
            return erro("not_found", "Rota indisponível.", 404)
        return erro_http

    @app.errorhandler(413)
    def corpo_grande(_erro_http):
        return erro("request_too_large", "O conteúdo enviado excede o limite permitido.", 413)

    return app
