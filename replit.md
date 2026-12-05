# SovietOS

An imported Python web app with a simulated Russian-language terminal and an embedded web/video viewer. Preserve the existing Python standard-library server and static frontend.

## Running on Replit

Use the **Start application** workflow (Run button). It executes:

```sh
PORT=5000 python -u main.py
```

The server binds to `0.0.0.0:5000` for Replit's web preview. No third-party packages, API keys, or external services are required to start it. `requirements.txt` contains comments only.

For manual use, `python main.py` starts the same server on port 8080 by default; set `PORT` to override it. `python web_app.py` is also supported.

## Using the app

The simulated lock screen displays the demo access code, `1986`. Enter it to open the terminal, then use `help` for available commands.

This is a simulation, not secure authentication: all visitors share one in-memory OS instance, and restarting the process resets it. Do not use the demo lock to protect private information.

External websites and videos depend on network availability and the destination site's embedding restrictions; not every URL can be displayed in the viewer.

## Main files

- `main.py`: startup entry point.
- `web_app.py`: HTTP server, API routes, and viewer rendering.
- `FakeOs.py`: simulated OS commands and state.
- `static/`: HTML, JavaScript, styles, and images.
