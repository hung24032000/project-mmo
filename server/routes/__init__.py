def register_routes(app):
    from server.routes.dashboard import bp as dashboard_bp
    from server.routes.jobs import bp as jobs_bp
    from server.routes.settings import bp as settings_bp

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(jobs_bp)
