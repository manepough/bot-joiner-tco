from flask import Flask, request
import requests
import os
import threading
import time

app = Flask(__name__)

auto_donate_threads = {}
command_queues: dict[str, list] = {}


COOKIE_MAP = {
    "null_mane1":  os.environ.get("ROBLOX_COOKIE_null_mane1"),
    "null_mane2":  os.environ.get("ROBLOX_COOKIE_null_mane2"),
    "null_mane3":  os.environ.get("ROBLOX_COOKIE_null_mane3"),
    "null_mane4":  os.environ.get("ROBLOX_COOKIE_null_mane4"),
    "null_mane5":  os.environ.get("ROBLOX_COOKIE_null_mane5"),
    "null_mane6":  os.environ.get("ROBLOX_COOKIE_null_mane6"),
    "null_mane7":  os.environ.get("ROBLOX_COOKIE_null_mane7"),
    "null_mane8":  os.environ.get("ROBLOX_COOKIE_null_mane8"),
    "null_mane9":  os.environ.get("ROBLOX_COOKIE_null_mane9"),
    "null_mane10": os.environ.get("ROBLOX_COOKIE_null_mane10"),
}


def get_cookie(alt: str):
    return COOKIE_MAP.get(alt) or os.environ.get(f"ROBLOX_COOKIE_{alt}")


def get_user_id(username: str):
    try:
        res = requests.post(
            "https://users.roblox.com/v1/usernames/users",
            json={"usernames": [username], "excludeBannedUsers": False},
            timeout=10
        )
        data = res.json().get("data", [])
        return data[0]["id"] if data else None
    except:
        return None


def get_presence(user_id: int, cookie: str):
    # Try presence API with cookie auth
    try:
        res = requests.post(
            "https://presence.roblox.com/v1/presence/users",
            json={"userIds": [user_id]},
            headers={
                "Cookie": f".ROBLOSECURITY={cookie}",
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://www.roblox.com"
            },
            timeout=10
        )
        data = res.json()
        presences = data.get("userPresences", [])
        if presences and presences[0].get("placeId"):
            return presences[0]
    except:
        pass

    # Fallback: try without cookie (public presence)
    try:
        res = requests.post(
            "https://presence.roblox.com/v1/presence/users",
            json={"userIds": [user_id]},
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0"
            },
            timeout=10
        )
        presences = res.json().get("userPresences", [])
        if presences:
            return presences[0]
    except:
        pass

    return None


def get_game_instances(place_id: int, cookie: str):
    """Get active servers for a place to find which one the user is in."""
    try:
        res = requests.get(
            f"https://games.roblox.com/v1/games/{place_id}/servers/Public?sortOrder=Asc&limit=100",
            headers={
                "Cookie": f".ROBLOSECURITY={cookie}",
                "User-Agent": "Mozilla/5.0"
            },
            timeout=10
        )
        return res.json().get("data", [])
    except:
        return []


def get_csrf(cookie: str):
    try:
        res = requests.post(
            "https://auth.roblox.com/v2/logout",
            headers={"Cookie": f".ROBLOSECURITY={cookie}"},
            timeout=10
        )
        return res.headers.get("x-csrf-token")
    except:
        return None


def do_join(place_id: int, job_id: str, cookie: str) -> str:
    csrf = get_csrf(cookie)
    if not csrf:
        return "Failed to get CSRF token."
    try:
        res = requests.post(
            "https://gamejoin.roblox.com/v1/join-game-instance",
            json={"placeId": place_id, "gameId": job_id, "isTeleport": False},
            headers={
                "Cookie": f".ROBLOSECURITY={cookie}",
                "Content-Type": "application/json",
                "x-csrf-token": csrf
            },
            timeout=10
        )
        if res.status_code == 200:
            return f"Joined. Place: {place_id}"
        elif res.status_code == 429:
            return "Server is full. Could not join."
        else:
            return f"Failed to join ({res.status_code})"
    except Exception as e:
        return f"Exception: {e}"


def resolve_and_join(main_username: str, alt: str) -> str:
    cookie = get_cookie(alt)
    if not cookie:
        return f"No cookie set for {alt}."

    uid = get_user_id(main_username)
    if not uid:
        return f"Cannot find user {main_username}."

    presence = get_presence(uid, cookie)
    if not presence:
        return "Cannot check presence. Make sure the main account is not on private mode."

    presence_type = presence.get("userPresenceType")
    print(f"[debug] {main_username} presence: {presence}")

    if presence_type == 0:
        return f"{main_username} is offline."
    if presence_type == 1:
        return f"{main_username} is online but not in a game."
    if presence_type == 3:
        return f"{main_username} is in Roblox Studio, not a game."
    if presence_type != 2:
        return f"{main_username} is not in a game (presence type: {presence_type})."

    place_id = presence.get("placeId")
    job_id   = presence.get("gameId")

    print(f"[debug] place_id={place_id} job_id={job_id}")

    if not place_id:
        return "Could not get place ID. The main account may have presence set to private."
    if not job_id:
        # No specific server ID — try joining any server in the place
        return do_join(place_id, "0", cookie)

    return do_join(place_id, job_id, cookie)


def push_command(alt: str, cmd: str):
    if alt not in command_queues:
        command_queues[alt] = []
    command_queues[alt].append(cmd)


@app.route("/join")
def route_join():
    main = request.args.get("username")
    alt  = request.args.get("alt")
    if not main or not alt:
        return "Missing params.", 400
    return resolve_and_join(main, alt)


@app.route("/rejoin")
def route_rejoin():
    alt = request.args.get("alt")
    if not alt:
        return "Missing alt.", 400
    cookie = get_cookie(alt)
    if not cookie:
        return f"No cookie for {alt}."
    alt_uid = get_user_id(alt)
    if not alt_uid:
        return f"Cannot resolve alt {alt}."
    presence = get_presence(alt_uid, cookie)
    if not presence or presence.get("userPresenceType") != 2:
        return f"{alt} is not in a game to rejoin."
    place_id = presence.get("placeId")
    job_id   = presence.get("gameId")
    if not place_id or not job_id:
        return "No game info to rejoin."
    result = do_join(place_id, job_id, cookie)
    if "full" in result.lower():
        return f"Server full. {alt} could not rejoin. Other alts still trying."
    return result


@app.route("/donatetimeonce")
def route_donate_once():
    alt = request.args.get("alt")
    if not alt:
        return "Missing alt.", 400
    push_command(alt, "donatetimeonce")
    return f"Donate time once sent to {alt}."


@app.route("/autodonatetime")
def route_auto_donate():
    alt    = request.args.get("alt")
    action = request.args.get("action", "start")
    if not alt:
        return "Missing alt.", 400

    if action == "start":
        if alt in auto_donate_threads:
            return f"Auto donate already running for {alt}."
        stop_event = threading.Event()
        auto_donate_threads[alt] = stop_event

        def loop():
            while not stop_event.is_set():
                push_command(alt, "donatetimeonce")
                time.sleep(5)
            auto_donate_threads.pop(alt, None)

        threading.Thread(target=loop, daemon=True).start()
        return f"Auto donate started for {alt}."

    elif action == "stop":
        if alt in auto_donate_threads:
            auto_donate_threads[alt].set()
            return f"Auto donate stopped for {alt}."
        return f"Auto donate was not running for {alt}."

    return "Unknown action.", 400


@app.route("/orbit")
def route_orbit():
    alt    = request.args.get("alt")
    target = request.args.get("target")
    if not alt or not target:
        return "Missing params.", 400
    push_command(alt, f"orbit:{target}")
    return f"Orbit command sent to {alt} targeting {target}."


@app.route("/fling")
def route_fling():
    alt    = request.args.get("alt")
    target = request.args.get("target")
    if not alt or not target:
        return "Missing params.", 400
    push_command(alt, f"fling:{target}")
    return f"Fling command sent to {alt} targeting {target}."


@app.route("/say")
def route_say():
    alt     = request.args.get("alt")
    message = request.args.get("message")
    if not alt or not message:
        return "Missing params.", 400
    push_command(alt, f"say:{message}")
    return f"Say command sent to {alt}."


@app.route("/poll")
def route_poll():
    alt = request.args.get("alt")
    if not alt:
        return "", 204
    queue = command_queues.get(alt, [])
    if queue:
        cmd = queue.pop(0)
        return cmd, 200
    return "", 204


@app.route("/")
def health():
    return "Backend running.", 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
