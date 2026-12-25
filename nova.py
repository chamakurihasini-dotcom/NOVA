import json, os, re, threading, time, urllib.request
import winsound
import tkinter as tk
from array import array
from collections import deque
import comtypes, pyttsx3
import sounddevice as sd
import speech_recognition as sr
import spotipy
from spotipy.oauth2 import SpotifyOAuth

URL = "https://hasinichamakuri.app.n8n.cloud/webhook/assistant"
KEY = "your-password-here"
APPS = {"chrome": "chrome", "vscode": "vscode:", "whatsapp": "whatsapp:",
        "notepad": "notepad", "fileexplorer": "explorer", "spotify": "spotify:"}
LOUD = 300   # raise if the room is noisy, lower if it misses you
r = sr.Recognizer()


sp = spotipy.Spotify(auth_manager=SpotifyOAuth(
    client_id="9b96b723db0f435b9a9b8637bc453c68",
    client_secret="def9f44e721449498fff4a996ca52342",
    redirect_uri="http://127.0.0.1:8888/callback",
    scope="user-modify-playback-state user-read-playback-state"))


def computer():
    """Return the ID of this laptop's Spotify app, not a speaker or TV."""
    for d in sp.devices()["devices"]:
        if d["type"] == "Computer":
            return d["id"]


def play_song(name):
    found = sp.search(q=name, type="track", limit=1)["tracks"]["items"]
    if not found:
        return "I couldn't find that song."
    device = computer()
    if not device:
        os.startfile("spotify:")
        for _ in range(10):
            time.sleep(1)
            device = computer()
            if device:
                break
    if not device:
        return "Open the Spotify app on your laptop and try again."
    sp.start_playback(device_id=device, uris=[found[0]["uri"]])
    return "Playing " + found[0]["name"]


def ring(label):
    show("Nova: Your " + label + " timer is done!")
    for _ in range(5):
        winsound.Beep(1000, 500)
        time.sleep(0.3)


def controls(command):
    command = command.strip(" .")
    if command in ("pause", "pause music", "stop", "stop music"):
        sp.pause_playback()
        return "Paused"
    if command in ("resume", "resume music", "continue"):
        sp.start_playback()
        return "Resuming"
    if command in ("next", "next song", "skip"):
        sp.next_track()
        return "Next song"
    if command in ("previous", "previous song", "go back"):
        sp.previous_track()
        return "Previous song"
    if "timer" in command:
        m = re.search(r"(\d+|a|an|one)[ -]*(second|minute|hour)", command)
        if not m:
            return "Say something like: set a timer for 5 minutes."
        amount = int(m[1]) if m[1].isdigit() else 1
        seconds = amount * {"second": 1, "minute": 60, "hour": 3600}[m[2]]
        label = f"{amount} {m[2]}"
        threading.Timer(seconds, ring, args=[label]).start()
        return "Timer set for " + label
    return None
from urllib.parse import quote
import xml.etree.ElementTree as ET

def fetch(url):
    with urllib.request.urlopen(url, timeout=15) as res:
        return res.read()

def weather(command):
    m = re.search(r"weather (?:in|at|of) ([a-z ]+)", command)
    city = m[1].replace(" today", "").strip() if m else "hyderabad"
    places = json.loads(fetch("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + quote(city))).get("results")
    if not places:
        return "I couldn't find that city."
    p = places[0]
    d = json.loads(fetch(
        f"https://api.open-meteo.com/v1/forecast?latitude={p['latitude']}&longitude={p['longitude']}"
        "&current=temperature_2m&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        "&timezone=auto&forecast_days=1"))
    day = d["daily"]
    return (f"It's {d['current']['temperature_2m']} degrees in {p['name']}. "
            f"High {day['temperature_2m_max'][0]}, low {day['temperature_2m_min'][0]}, "
            f"with a {day['precipitation_probability_max'][0]} percent chance of rain.")

def news(command):
    m = re.search(r"news (?:about|on) (.+)", command)
    base = "https://news.google.com/rss"
    if m:
        base += "/search?q=" + quote(m[1]) + "&"
    else:
        base += "?"
    items = ET.fromstring(fetch(base + "hl=en-IN&gl=IN&ceid=IN:en")).findall(".//item")[:3]
    if not items:
        return "I couldn't find any news."
    return "Here are the headlines. " + ". ".join(i.findtext("title") for i in items)


def answer(command):
    command = command.lower().strip()
    command = command.replace("open spotify and ", "")
    try:
        reply = controls(command)
        if reply:
            return reply
        if not command.startswith("play "):
            if re.search(r"\bweather\b", command):
                return weather(command)
            if re.search(r"\bnews\b", command):
                return news(command)
        if command.startswith("play "):
            return play_song(command[5:])
        if command.startswith("open "):
            name = command[5:].replace(" ", "").replace(".", "")
            if name in APPS:
                os.startfile(APPS[name])
                return "Opening " + command[5:]
            return "That app is not on my list."
        req = urllib.request.Request(
            URL, data=json.dumps({"message": command}).encode(),
            headers={"Content-Type": "application/json", "X-Nova-Key": KEY})
        with urllib.request.urlopen(req, timeout=60) as res:
            return res.read().decode()
    except Exception as e:
        return f"Something went wrong: {e}"


def show(line):
    root.after(0, lambda: (box.insert("end", line + "\n\n"), box.see("end")))


def record():
    """Record until about 1 second of quiet after you stop speaking."""
    before = deque(maxlen=3)
    audio, quiet = [], 0
    with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16") as s:
        while True:
            chunk = bytes(s.read(1600)[0])   # 0.1 seconds
            samples = array("h", chunk)
            loud = sum(map(abs, samples)) / len(samples) > LOUD
            if not audio:
                before.append(chunk)
                if loud:
                    audio = list(before)
                continue
            audio.append(chunk)
            quiet = 0 if loud else quiet + 1
            if quiet >= 10 or len(audio) >= 150:
                return b"".join(audio)


def listen():
    comtypes.CoInitialize()
    while True:
        try:
            data = record()
            heard = r.recognize_google(sr.AudioData(data, 16000, 2)).lower()
            if "nova" not in heard:
                continue
            command = heard.split("nova", 1)[1].strip()
            show("You: " + command)
            reply = answer(command) if command else "Yes?"
            show("Nova: " + reply)
            engine = pyttsx3.init()
            engine.say(reply)
            engine.runAndWait()
        except sr.UnknownValueError:
            pass
        except Exception as e:
            show(f"Error: {e}")


def send(event=None):
    text = entry.get().strip()
    if text:
        entry.delete(0, "end")
        show("You: " + text)
        threading.Thread(target=lambda: show("Nova: " + answer(text)), daemon=True).start()


# ---------- floating ball ----------
root = tk.Tk()
root.overrideredirect(True)                      # no title bar
root.attributes("-topmost", True)
root.attributes("-transparentcolor", "magenta")  # makes the corners invisible
x, y = root.winfo_screenwidth() - 110, root.winfo_screenheight() - 160
root.geometry(f"80x80+{x}+{y}")

ball = tk.Canvas(root, width=80, height=80, bg="magenta", highlightthickness=0)
ball.pack()
ball.create_oval(5, 5, 75, 75, fill="#6c4cff", outline="")
ball.create_text(40, 40, text="Nova", fill="white", font=("Segoe UI", 12, "bold"))

# ---------- chat window ----------
chat = tk.Toplevel(root)
chat.title("Nova")
chat.attributes("-topmost", True)
chat.geometry(f"360x420+{x - 290}+{y - 470}")
chat.protocol("WM_DELETE_WINDOW", chat.withdraw)
chat.withdraw()

entry = tk.Entry(chat, font=("Segoe UI", 11))
entry.pack(side="bottom", fill="x", padx=8, pady=8)
entry.bind("<Return>", send)
box = tk.Text(chat, wrap="word", font=("Segoe UI", 10))
box.pack(fill="both", expand=True)

# ---------- click, drag, quit ----------
start = {}


def press(e):
    start.update(x=e.x, y=e.y, moved=False)


def drag(e):
    if abs(e.x - start["x"]) + abs(e.y - start["y"]) > 3:
        start["moved"] = True
        root.geometry(f"+{e.x_root - start['x']}+{e.y_root - start['y']}")


def release(e):
    if not start["moved"]:
        chat.deiconify() if chat.state() == "withdrawn" else chat.withdraw()


ball.bind("<Button-1>", press)
ball.bind("<B1-Motion>", drag)
ball.bind("<ButtonRelease-1>", release)
ball.bind("<Button-3>", lambda e: root.destroy())

threading.Thread(target=listen, daemon=True).start()
show("Say 'Nova ...' or type below and press Enter.")
root.mainloop()