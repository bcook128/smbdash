#!/usr/bin/env python3
import curses
import subprocess
import time
import psutil
import re

REFRESH = 3  # seconds between updates

# ---------- helpers ----------
def run(cmd):
    try:
        return subprocess.check_output(cmd, shell=True, text=True, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError:
        return ""

def parse_processes(output):
    """Return dict: pid -> (username, machine)"""
    lines = output.strip().splitlines()
    procmap = {}
    for line in lines[4:]:
        parts = line.split()
        if len(parts) >= 4 and parts[0].isdigit():
            pid, user, group, machine = parts[:4]
            procmap[pid] = (user, machine)
    return procmap

def parse_locks(output, procmap):
    """Return list of (user, mode, filename)"""
    lines = output.strip().splitlines()
    locks = []
    for line in lines:
        if re.match(r"^\d+", line):
            parts = line.split()
            if len(parts) >= 7:
                pid = parts[0]
                rw = parts[3]
                filename = " ".join(parts[6:])
                user, host = procmap.get(pid, ("?", "?"))
                locks.append((user, rw, filename))
    if not locks:
        locks = [("—", "", "(no active file locks)")]
    return locks

def center_text(win, text, y):
    _, w = win.getmaxyx()
    win.addstr(y, max(0, (w - len(text)) // 2), text)

# ---------- main dashboard ----------
def dashboard(stdscr):
    curses.curs_set(0)
    curses.start_color()
    curses.use_default_colors()

    # color pairs
    curses.init_pair(1, curses.COLOR_CYAN, -1)    # usernames
    curses.init_pair(2, curses.COLOR_RED, -1)     # RDWR
    curses.init_pair(3, curses.COLOR_GREEN, -1)   # RDONLY
    curses.init_pair(4, curses.COLOR_YELLOW, -1)  # titles

    while True:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        half_h = h // 2
        half_w = w // 2

        # fetch data
        procs_out = run("sudo smbstatus --processes")
        locks_out = run("sudo smbstatus --locks")
        procmap = parse_processes(procs_out)
        locks = parse_locks(locks_out, procmap)

        version = run("smbd --version").strip()
        cpu = psutil.cpu_percent()
        mem = psutil.virtual_memory().percent
        uptime = time.strftime("%H:%M:%S", time.gmtime(time.time() - psutil.boot_time()))
        net = psutil.net_io_counters()

        # draw boxes (quadrants)
        q1 = curses.newwin(half_h, half_w, 0, 0)
        q2 = curses.newwin(half_h, w - half_w, 0, half_w)
        q3 = curses.newwin(h - half_h, half_w, half_h, 0)
        q4 = curses.newwin(h - half_h, w - half_w, half_h, half_w)

        for win in (q1, q2, q3, q4):
            win.box()

        # titles
        q1.addstr(0, 2, " Active Users / Connections ", curses.color_pair(4) | curses.A_BOLD)
        q2.addstr(0, 2, " Active File Locks ", curses.color_pair(4) | curses.A_BOLD)
        q3.addstr(0, 2, " Server Info ", curses.color_pair(4) | curses.A_BOLD)
        q4.addstr(0, 2, " Network I/O ", curses.color_pair(4) | curses.A_BOLD)

        # quadrant 1: connections
        q1.addstr(1, 1, f"{'PID':<6} {'USER':<10} MACHINE")
        for i, (pid, (user, host)) in enumerate(procmap.items(), start=2):
            if i >= half_h - 1: break
            q1.addstr(i, 1, f"{pid:<6} ", curses.A_DIM)
            q1.addstr(f"{user:<10}", curses.color_pair(1))
            q1.addstr(f"{host}")

        # quadrant 2: locks
        q2.addstr(1, 1, f"{'USER':<10} {'MODE':<6} FILE")
        for i, (user, rw, file) in enumerate(locks, start=2):
            if i >= half_h - 1: break
            color = curses.color_pair(2) if rw == "RDWR" else curses.color_pair(3)
            q2.addstr(i, 1, f"{user:<10}", curses.color_pair(1))
            q2.addstr(f"{rw:<6}", color)
            q2.addstr(f"{file}")

        # quadrant 3: server info
        info_lines = [
            f"Samba: {version}",
            f"CPU: {cpu:.1f}%",
            f"RAM: {mem:.1f}%",
            f"Uptime: {uptime}",
        ]
        for i, line in enumerate(info_lines, start=2):
            q3.addstr(i, 2, line)

        # quadrant 4: network
        q4.addstr(2, 2, f"Sent: {net.bytes_sent/1e6:.2f} MB")
        q4.addstr(3, 2, f"Recv: {net.bytes_recv/1e6:.2f} MB")

        # footer
        center_text(stdscr, f"Updated: {time.strftime('%H:%M:%S')} | Refresh every {REFRESH}s | Ctrl+C to exit", h-1)

        # refresh everything
        for win in (q1, q2, q3, q4, stdscr):
            win.noutrefresh()
        curses.doupdate()

        time.sleep(REFRESH)

# ---------- entry ----------
if __name__ == "__main__":
    curses.wrapper(dashboard)
