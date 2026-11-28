
import os
import time
import json
import socket
import subprocess
import urllib.request
import urllib.error
from pathlib import Path

import psutil


# ==================================================
# CONFIGURATION
# ==================================================

HUB_URL = os.environ.get("HUB_URL", "").rstrip("/")
DELL_AGENT_TOKEN = os.environ.get("DELL_AGENT_TOKEN", "")

SERVER_DIR = Path(
    os.environ.get(
        "MINECRAFT_SERVER_DIR",
        str(Path.home() / "Desktop" / "Minecraft")
    )
).expanduser().resolve()

START_SCRIPT = os.environ.get(
    "MINECRAFT_START_SCRIPT",
    "Demarrer-Serveur.sh"
)

TMUX_SESSION = os.environ.get(
    "MINECRAFT_TMUX_SESSION",
    "kelyanti-mc"
)

HEARTBEAT_INTERVAL = 20
COMMAND_INTERVAL = 4
LOG_LINES = 100

LOG_FILE = SERVER_DIR / "logs" / "latest.log"


# ==================================================
# HTTP COMMUNICATION WITH RENDER
# ==================================================

def api_request(endpoint, method="GET", data=None):
    if not HUB_URL or not DELL_AGENT_TOKEN:
        raise RuntimeError("HUB_URL ou DELL_AGENT_TOKEN manquant.")

    url = HUB_URL + endpoint

    headers = {
        "X-Dell-Token": DELL_AGENT_TOKEN,
        "User-Agent": "Kelyanti-Dell-Agent/1.0"
    }

    body = None

    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        url,
        data=body,
        headers=headers,
        method=method
    )

    with urllib.request.urlopen(request, timeout=15) as response:
        content = response.read().decode("utf-8")
        return json.loads(content) if content else {}


# ==================================================
# MINECRAFT DETECTION
# ==================================================

def minecraft_process_running():
    for process in psutil.process_iter(["name", "cmdline"]):
        try:
            name = (process.info.get("name") or "").lower()
            command = " ".join(process.info.get("cmdline") or []).lower()

            if (
                name in ("java", "javaw")
                and (
                    "purpur.jar" in command
                    or "server.jar" in command
                )
            ):
                return True

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return False


def tmux_session_exists():
    result = subprocess.run(
        ["tmux", "has-session", "-t", TMUX_SESSION],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    return result.returncode == 0


# ==================================================
# MINECRAFT CONSOLE
# ==================================================

def send_console(command):
    command = str(command).strip()

    if (
        not command
        or len(command) > 200
        or "\n" in command
        or "\r" in command
    ):
        raise ValueError("Commande Minecraft invalide.")

    if not tmux_session_exists():
        raise RuntimeError("La session Minecraft tmux est introuvable.")

    subprocess.run(
        [
            "tmux",
            "send-keys",
            "-t",
            TMUX_SESSION,
            "-l",
            command
        ],
        check=True,
        timeout=10
    )

    subprocess.run(
        [
            "tmux",
            "send-keys",
            "-t",
            TMUX_SESSION,
            "Enter"
        ],
        check=True,
        timeout=10
    )


# ==================================================
# START / STOP / RESTART
# ==================================================

def start_server():
    if minecraft_process_running():
        return "Le serveur Minecraft est déjà démarré."

    if not SERVER_DIR.is_dir():
        raise RuntimeError(
            "Dossier Minecraft introuvable : " + str(SERVER_DIR)
        )

    script = SERVER_DIR / START_SCRIPT

    if not script.is_file():
        raise RuntimeError(
            "Script de démarrage introuvable : " + str(script)
        )

    if tmux_session_exists():
        subprocess.run(
            [
                "tmux",
                "send-keys",
                "-t",
                TMUX_SESSION,
                "-l",
                "bash " + START_SCRIPT
            ],
            check=True,
            timeout=10
        )
        subprocess.run(
            ["tmux", "send-keys", "-t", TMUX_SESSION, "Enter"],
            check=True,
            timeout=10
        )
    else:
        subprocess.run(
            [
                "tmux",
                "new-session",
                "-d",
                "-s",
                TMUX_SESSION,
                "-c",
                str(SERVER_DIR),
                "bash",
                START_SCRIPT
            ],
            check=True,
            timeout=15
        )

    return "Demande de démarrage envoyée."


def stop_server():
    if not minecraft_process_running():
        return "Le serveur Minecraft est déjà arrêté."

    send_console("stop")
    return "Commande stop envoyée au serveur."


def restart_server():
    if minecraft_process_running():
        send_console("stop")

        # Attend l'arrêt normal du serveur.
        for _ in range(60):
            time.sleep(2)

            if not minecraft_process_running():
                break

        if minecraft_process_running():
            raise RuntimeError(
                "Le serveur ne s'est pas arrêté dans le délai prévu."
            )

    return start_server()


# ==================================================
# LOGS
# ==================================================

def read_logs():
    try:
        if not LOG_FILE.is_file():
            return "Le fichier logs/latest.log est introuvable."

        with LOG_FILE.open(
            "r",
            encoding="utf-8",
            errors="replace"
        ) as file:
            lines = file.readlines()

        return "".join(lines[-LOG_LINES:])[-12000:]

    except OSError as exc:
        return "Impossible de lire les logs : " + str(exc)


# ==================================================
# DELL MONITORING
# ==================================================

def collect_status():
    memory = psutil.virtual_memory()
    uptime = int(time.time() - psutil.boot_time())

    return {
        "hostname": socket.gethostname(),
        "cpu_percent": psutil.cpu_percent(interval=0.5),
        "memory_percent": memory.percent,
        "memory_used_gb": round(
            memory.used / (1024 ** 3), 2
        ),
        "memory_total_gb": round(
            memory.total / (1024 ** 3), 2
        ),
        "uptime_seconds": uptime,
        "minecraft_running": minecraft_process_running(),
        "minecraft_logs": read_logs()
    }


def send_heartbeat():
    data = collect_status()
    return api_request(
        "/api/dell/heartbeat",
        method="POST",
        data=data
    )


# ==================================================
# COMMAND QUEUE
# ==================================================

def execute_command(command):
    action = command.get("action")
    payload = command.get("payload") or {}

    if action == "start":
        return start_server()

    if action == "stop":
        return stop_server()

    if action == "restart":
        return restart_server()

    if action == "command":
        game_command = payload.get("command", "")
        send_console(game_command)
        return "Commande Minecraft envoyée."

    raise ValueError("Action inconnue.")


def report_result(command_id, success, result):
    return api_request(
        "/api/dell/commands/result",
        method="POST",
        data={
            "id": command_id,
            "success": success,
            "result": str(result)[:2000]
        }
    )


def poll_commands():
    response = api_request("/api/dell/commands")
    command = response.get("command")

    if not command:
        return

    command_id = command.get("id")

    try:
        result = execute_command(command)
        report_result(command_id, True, result)
        print("[COMMANDE OK]", command_id, result)

    except Exception as exc:
        message = type(exc).__name__ + ": " + str(exc)
        print("[COMMANDE ERREUR]", command_id, message)

        try:
            report_result(command_id, False, message)
        except Exception as report_error:
            print("[ERREUR RAPPORT]", report_error)


# ==================================================
# MAIN LOOP
# ==================================================

def main():
    if not HUB_URL:
        raise RuntimeError("La variable HUB_URL est obligatoire.")

    if not DELL_AGENT_TOKEN:
        raise RuntimeError("La variable DELL_AGENT_TOKEN est obligatoire.")

    if not SERVER_DIR.is_dir():
        raise RuntimeError(
            "Dossier Minecraft introuvable : " + str(SERVER_DIR)
        )

    print("======================================")
    print("       KELYANTI DELL AGENT")
    print("======================================")
    print("Hub :", HUB_URL)
    print("Dossier Minecraft :", SERVER_DIR)
    print("Session tmux :", TMUX_SESSION)
    print("Agent démarré.")
    print("======================================")

    last_heartbeat = 0

    while True:
        now = time.time()

        if now - last_heartbeat >= HEARTBEAT_INTERVAL:
            try:
                send_heartbeat()
                print("[OK] Signal Dell envoyé.")
            except Exception as exc:
                print("[ERREUR] Signal Dell :", exc)

            last_heartbeat = now

        try:
            poll_commands()
        except Exception as exc:
            print("[ERREUR] Récupération des commandes :", exc)

        time.sleep(COMMAND_INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nArrêt de l'agent demandé.")
    except Exception as exc:
        print("[ERREUR FATALE]", exc)
