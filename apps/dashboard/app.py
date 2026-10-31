import os
from flask import Flask, render_template

app = Flask(
    __name__,
    template_folder="templates",
    static_folder="static",
)

# Prevent stale template and asset caching during development & test runs
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


@app.after_request
def add_cache_control_headers(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@app.get("/")
def dashboard():
    return render_template("index.html")


@app.get("/favicon.ico")
def favicon():
    return ("", 204)


if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    port = int(os.getenv("PORT", "5001"))

    if debug_mode:
        app.run(
            host="0.0.0.0",
            port=port,
            debug=True,
        )
    else:
        try:
            from waitress import serve
            serve(app, host="0.0.0.0", port=port)
        except ImportError:
            app.run(
                host="0.0.0.0",
                port=port,
                debug=False,
            )
