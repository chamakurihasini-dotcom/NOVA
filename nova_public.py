import base64, json, os, re, sys, threading, time, urllib.request, winsound
import xml.etree.ElementTree as ET
from urllib.parse import quote
from array import array
from collections import deque
import tkinter as tk
import comtypes, pyttsx3
import sounddevice as sd
import speech_recognition as sr
import spotipy
from spotipy.oauth2 import SpotifyOAuth

# Optional: put nova_settings.json next to the app to use your own accounts
FOLDER = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
try:
    with open(os.path.join(FOLDER, "nova_settings.json"), encoding="utf-8-sig") as f:
        SETTINGS = json.load(f)
except FileNotFoundError:
    SETTINGS = {}

APPS = {"chrome": "chrome", "vscode": "vscode:", "whatsapp": "whatsapp:",
        "notepad": "notepad", "fileexplorer": "explorer", "spotify": "spotify:"}
LOUD = 300
r = sr.Recognizer()

sp = None
if SETTINGS.get("spotify_client_id"):
    sp = spotipy.Spotify(auth_manager=SpotifyOAuth(
        client_id=SETTINGS["spotify_client_id"],
        client_secret=SETTINGS["spotify_client_secret"],
        redirect_uri="http://127.0.0.1:8888/callback",
        scope="user-modify-playback-state user-read-playback-state",
        cache_path=os.path.join(FOLDER, ".cache")))


def computer():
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
        return "Open the Spotify app and try again."
    sp.start_playback(device_id=device, uris=[found[0]["uri"]])
    return "Playing " + found[0]["name"]


def ring(label):
    show("Nova: Your " + label + " timer is done!")
    for _ in range(5):
        winsound.Beep(1000, 500)
        time.sleep(0.3)


def controls(command):
    command = command.strip(" .")
    music = {"pause": "pause_playback", "stop": "pause_playback",
             "resume": "start_playback", "next": "next_track",
             "next song": "next_track", "previous": "previous_track",
             "previous song": "previous_track"}
    if sp is None and (command in music or command.startswith("play ")):
        return "Music needs your own Spotify settings."
    if command in music:
        getattr(sp, music[command])()
        return "Okay"
    if "timer" in command:
        m = re.search(r"(\d+|a|an|one)[ -]*(second|minute|hour)", command)
        if not m:
            return "Say something like: set a timer for 5 minutes."
        amount = int(m[1]) if m[1].isdigit() else 1
        label = f"{amount} {m[2]}"
        seconds = amount * {"second": 1, "minute": 60, "hour": 3600}[m[2]]
        threading.Timer(seconds, ring, args=[label]).start()
        return "Timer set for " + label
    return None


def fetch(url):
    with urllib.request.urlopen(url, timeout=15) as res:
        return res.read()


def weather(command):
    m = re.search(r"weather (?:in|at|of) ([a-z ]+)", command)
    if not m:
        return "Say the city, for example: weather in Mumbai."
    city = m[1].replace(" today", "").strip()
    found = json.loads(fetch("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + quote(city))).get("results")
    if not found:
        return "I couldn't find that city."
    p = found[0]
    d = json.loads(fetch(
        f"https://api.open-meteo.com/v1/forecast?latitude={p['latitude']}&longitude={p['longitude']}"
        "&current=temperature_2m&timezone=auto"))
    return f"It's {d['current']['temperature_2m']} degrees in {p['name']}."


def news(command):
    m = re.search(r"news (?:about|on) (.+)", command)
    url = "https://news.google.com/rss" + ("/search?q=" + quote(m[1]) + "&" if m else "?")
    items = ET.fromstring(fetch(url + "hl=en-IN&gl=IN&ceid=IN:en")).findall(".//item")[:3]
    if not items:
        return "I couldn't find any news."
    return "Here are the headlines. " + ". ".join(i.findtext("title") for i in items)


def answer(command):
    command = command.lower().strip().replace("open spotify and ", "")
    try:
        reply = controls(command)
        if reply:
            return reply
        if command.startswith("play "):
            return play_song(command[5:])
        if re.search(r"\bweather\b", command):
            return weather(command)
        if re.search(r"\bnews\b", command):
            return news(command)
        if command.startswith("open "):
            name = command[5:].replace(" ", "").replace(".", "")
            if name in APPS:
                os.startfile(APPS[name])
                return "Opening " + command[5:]
            return "That app is not on my list."
        if not SETTINGS.get("url"):
            return "I can open apps, set timers, and get weather and news. Questions and email need your own setup."
        login = base64.b64encode(("nova:" + SETTINGS["password"]).encode()).decode()
        req = urllib.request.Request(
            SETTINGS["url"], data=json.dumps({"message": command}).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Basic " + login})
        with urllib.request.urlopen(req, timeout=60) as res:
            return res.read().decode()
    except Exception as e:
        return f"Something went wrong: {e}"


def show(line):
    root.after(0, lambda: (box.insert("end", line + "\n\n"), box.see("end")))


def record():
    before = deque(maxlen=3)
    audio, quiet = [], 0
    with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16") as s:
        while True:
            chunk = bytes(s.read(1600)[0])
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
            heard = r.recognize_google(sr.AudioData(record(), 16000, 2)).lower()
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


root = tk.Tk()
root.overrideredirect(True)
root.attributes("-topmost", True)
root.attributes("-transparentcolor", "magenta")
x, y = root.winfo_screenwidth() - 110, root.winfo_screenheight() - 160
root.geometry(f"80x80+{x}+{y}")
ball = tk.Canvas(root, width=80, height=80, bg="magenta", highlightthickness=0)
ball.pack()
ball.create_oval(5, 5, 75, 75, fill="#6c4cff", outline="")
ball.create_text(40, 40, text="Nova", fill="white", font=("Segoe UI", 12, "bold"))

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