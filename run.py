from app import create_app

app = create_app()

if __name__ == '__main__':
    if not (app.config["FRONTEND_DIST"] / "index.html").is_file():
        print("Interface sem build. Execute npm --prefix frontend run build ou use o Vite em desenvolvimento.")
    chave = {"gemini": "GEMINI_API_KEY", "nvidia": "NVIDIA_API_KEY"}.get(app.config["AI_PROVIDER"])
    if not chave or not app.config[chave]:
        print("Chat indisponível. Configure o provedor e a chave de IA.")
    app.run(host="127.0.0.1", port=app.config["LOCAL_PORT"])
