"""
Square Wave Frequency Display
Reads voltage + frequency from Arduino Mega 2560 via COM9 (115200 baud)
and shows a real-time chart with statistics.
"""

import sys
import time
import threading
from collections import deque

import serial
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.gridspec import GridSpec

# ── Configuration ────────────────────────────────────────────────────────────
SERIAL_PORT   = "COM9"
BAUD_RATE     = 115200
BUFFER_SIZE   = 200        # number of samples shown on chart
UPDATE_MS     = 50         # animation refresh interval (ms)
STATS_HISTORY = 500        # samples used for min/max/avg statistics

# ── Shared state (filled by reader thread) ───────────────────────────────────
lock       = threading.Lock()
voltages   = deque([0.0] * BUFFER_SIZE, maxlen=BUFFER_SIZE)
freqs      = deque([0.0] * BUFFER_SIZE, maxlen=BUFFER_SIZE)
times_s    = deque([0.0] * BUFFER_SIZE, maxlen=BUFFER_SIZE)
freq_hist  = deque(maxlen=STATS_HISTORY)

t0 = time.time()


def serial_reader():
    """Background thread: parse serial lines and push into deques."""
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        print(f"[serial] Connected to {SERIAL_PORT} @ {BAUD_RATE} baud")
        # Flush startup message
        time.sleep(0.5)
        ser.reset_input_buffer()
    except serial.SerialException as e:
        print(f"[serial] ERROR: {e}")
        sys.exit(1)

    while True:
        try:
            raw = ser.readline().decode("utf-8", errors="ignore").strip()
            if "," not in raw:
                continue
            parts = raw.split(",")
            if len(parts) != 2:
                continue
            voltage = float(parts[0])
            freq    = float(parts[1])
            now     = time.time() - t0

            with lock:
                voltages.append(voltage)
                freqs.append(freq)
                times_s.append(now)
                if freq > 0:
                    freq_hist.append(freq)

        except (ValueError, serial.SerialException):
            pass


def calculate_frequency(freq_data):
    """Return (current, min, max, avg) from deque snapshot."""
    arr = np.array(freq_data, dtype=float)
    active = arr[arr > 0]
    if len(active) == 0:
        return 0.0, 0.0, 0.0, 0.0
    return float(active[-1]), float(active.min()), float(active.max()), float(active.mean())


# ── Figure setup ─────────────────────────────────────────────────────────────
fig = plt.figure(figsize=(13, 8), facecolor="#1e1e2e")
fig.canvas.manager.set_window_title("Square Wave Frequency Analyzer")

gs = GridSpec(3, 1, figure=fig, hspace=0.45,
              top=0.93, bottom=0.08, left=0.08, right=0.97)

DARK_BG   = "#1e1e2e"
PANEL_BG  = "#2a2a3e"
BLUE      = "#89b4fa"
GREEN     = "#a6e3a1"
RED       = "#f38ba8"
YELLOW    = "#f9e2af"
TEXT      = "#cdd6f4"
SUBTEXT   = "#a6adc8"

def style_ax(ax, title, ylabel, ylim=None):
    ax.set_facecolor(PANEL_BG)
    ax.tick_params(colors=SUBTEXT, labelsize=9)
    for spine in ax.spines.values():
        spine.set_edgecolor("#45475a")
    ax.set_title(title, color=TEXT, fontsize=11, pad=6)
    ax.set_ylabel(ylabel, color=SUBTEXT, fontsize=9)
    ax.grid(True, color="#45475a", linewidth=0.5, alpha=0.7)
    if ylim:
        ax.set_ylim(*ylim)

# Subplot 1 – voltage waveform
ax_volt = fig.add_subplot(gs[0])
style_ax(ax_volt, "Voltage — Pin A0", "Voltage (V)", ylim=(-0.15, 2.4))
ax_volt.axhline(1.0, color="#45475a", linewidth=0.8, linestyle="--")  # 1V threshold line
thresh_lbl = ax_volt.text(1, 1.0, "  threshold ~1V", color="#45475a", fontsize=8, va="bottom")
line_volt, = ax_volt.plot([], [], color=BLUE, linewidth=1.4, label="Voltage (V)")
ax_volt.legend(loc="upper right", facecolor=PANEL_BG, edgecolor="#45475a",
               labelcolor=TEXT, fontsize=9)

# Subplot 2 – frequency waveform
ax_freq = fig.add_subplot(gs[1])
style_ax(ax_freq, "Measured Frequency", "Frequency (Hz)")
line_freq, = ax_freq.plot([], [], color=GREEN, linewidth=1.4, label="Frequency (Hz)")
ax_freq.legend(loc="upper right", facecolor=PANEL_BG, edgecolor="#45475a",
               labelcolor=TEXT, fontsize=9)

# Subplot 3 – statistics panel
ax_stats = fig.add_subplot(gs[2])
ax_stats.set_facecolor(PANEL_BG)
ax_stats.axis("off")
ax_stats.set_title("Statistics", color=TEXT, fontsize=11, pad=6)

stat_labels = ["Current", "Minimum", "Maximum", "Average"]
stat_colors = [YELLOW, BLUE, RED, GREEN]
stat_texts  = []
for i, (label, color) in enumerate(zip(stat_labels, stat_colors)):
    x = 0.04 + i * 0.245
    ax_stats.text(x, 0.82, label, transform=ax_stats.transAxes,
                  color=SUBTEXT, fontsize=10, ha="left")
    t = ax_stats.text(x, 0.35, "-- Hz", transform=ax_stats.transAxes,
                      color=color, fontsize=22, fontweight="bold", ha="left")
    stat_texts.append(t)

# Figure title
fig.text(0.5, 0.97, "Arduino Mega 2560 · Square Wave Frequency Analyzer · COM9",
         ha="center", color=TEXT, fontsize=13, fontweight="bold")


# ── Animation callback ────────────────────────────────────────────────────────
def animate(_frame):
    with lock:
        v_snap  = list(voltages)
        f_snap  = list(freqs)
        t_snap  = list(times_s)
        fh_snap = list(freq_hist)

    xs = list(range(len(v_snap)))

    # Voltage plot
    line_volt.set_data(xs, v_snap)
    ax_volt.set_xlim(0, len(v_snap) - 1)

    # Frequency plot
    line_freq.set_data(xs, f_snap)
    ax_freq.set_xlim(0, len(f_snap) - 1)
    max_f = max(f_snap) if any(f > 0 for f in f_snap) else 10
    ax_freq.set_ylim(0, max(max_f * 1.25, 5))

    # Statistics
    cur, mn, mx, avg = calculate_frequency(fh_snap)
    values = [cur, mn, mx, avg]
    for txt, val in zip(stat_texts, values):
        if val == 0.0:
            txt.set_text("--  Hz")
        elif val >= 1000:
            txt.set_text(f"{val/1000:.3f} kHz")
        else:
            txt.set_text(f"{val:.2f} Hz")

    return (line_volt, line_freq, *stat_texts)


if __name__ == "__main__":
    reader = threading.Thread(target=serial_reader, daemon=True)
    reader.start()

    ani = animation.FuncAnimation(
        fig, animate, interval=UPDATE_MS, blit=True, cache_frame_data=False
    )

    print("Chart open. Close the window to exit.")
    plt.show()
