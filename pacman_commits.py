#!/usr/bin/env python3
"""
pacman_commits.py — Dessine Pac-Man et des fantômes dans le graphe
de contributions GitHub en créant des commits antidatés.

Le graphe GitHub est une grille de 7 lignes (dimanche -> samedi)
sur ~53 colonnes (semaines). Chaque "pixel" du motif devient un jour,
et l'intensité du vert dépend du nombre de commits ce jour-là.

Usage :
    python pacman_commits.py --preview                      # aperçu terminal, rien n'est créé
    python pacman_commits.py --repo ./mon-depot             # 52 dernières semaines
    python pacman_commits.py --repo ./mon-depot --year 2025 # une année précise
    puis :  cd mon-depot && git push -u origin main
"""

import argparse
import datetime as dt
import os
import subprocess
import sys

# ---------------------------------------------------------------------------
# Sprites (7 lignes). '.' = vide, '1'..'4' = intensité du vert.
# ---------------------------------------------------------------------------
PACMAN = [
    "..444..",
    ".44444.",
    "4444...",
    "444....",
    "4444...",
    ".44444.",
    "..444..",
]

GHOST = [
    "..333..",
    ".33333.",
    "3133133",
    "3133133",
    "3333333",
    "3333333",
    "3.3.3.3",
]

PELLET_ROW = 3      # ligne du milieu (mercredi)
PELLET_LEVEL = "2"

# Nombre de commits par niveau d'intensité.
# GitHub calcule les nuances par quartiles : des écarts nets donnent un rendu propre.
LEVEL_COMMITS = {"1": 1, "2": 4, "3": 8, "4": 14}


def build_pattern(width=52, n_ghosts=4):
    """Assemble : fantômes -> Pac-Man -> pastilles, sur `width` colonnes."""
    rows = [""] * 7

    def add(sprite):
        for i in range(7):
            rows[i] += sprite[i]

    def gap(n=1):
        add(["." * n] * 7)

    gap(1)
    for g in range(n_ghosts):
        add(GHOST)
        gap(1)
    gap(1)
    add(PACMAN)
    gap(1)

    # Pastilles une colonne sur deux jusqu'au bout
    while len(rows[0]) < width:
        col = ["."] * 7
        if (len(rows[0]) % 2) == 0:
            col[PELLET_ROW] = PELLET_LEVEL
        add(col)

    return [r[:width] for r in rows]


def start_date(year=None):
    """Dimanche correspondant à la colonne 0 du graphe."""
    if year:
        jan1 = dt.date(year, 1, 1)
        # GitHub commence l'année à la semaine contenant le 1er janvier ;
        # on prend le premier dimanche complet pour ne rien perdre.
        offset = (6 - jan1.weekday()) % 7  # weekday(): lundi=0 ... dimanche=6
        return jan1 + dt.timedelta(days=offset)
    today = dt.date.today()
    this_sunday = today - dt.timedelta(days=(today.weekday() + 1) % 7)
    return this_sunday - dt.timedelta(weeks=52)


def pixels_to_days(pattern, start):
    """Renvoie [(date, nb_commits), ...] en ignorant les dates futures."""
    today = dt.date.today()
    out = []
    for c in range(len(pattern[0])):
        for r in range(7):
            ch = pattern[r][c]
            if ch == ".":
                continue
            day = start + dt.timedelta(weeks=c, days=r)
            if day > today:
                continue
            out.append((day, LEVEL_COMMITS[ch]))
    return out


def preview(pattern):
    shades = {".": "\033[48;5;236m  ", "1": "\033[48;5;22m  ",
              "2": "\033[48;5;28m  ", "3": "\033[48;5;34m  ",
              "4": "\033[48;5;46m  "}
    for row in pattern:
        print("".join(shades[ch] for ch in row) + "\033[0m")


def git(repo, *args, **kw):
    return subprocess.run(["git", "-C", repo, *args], check=True, **kw)


def make_commits(repo, days, name=None, email=None, branch="main"):
    """Crée tous les commits d'un coup via `git fast-import` (rapide)."""
    os.makedirs(repo, exist_ok=True)
    if not os.path.isdir(os.path.join(repo, ".git")):
        git(repo, "init", "-q", "-b", branch)
    if name:
        git(repo, "config", "user.name", name)
    if email:
        git(repo, "config", "user.email", email)

    def cfg(key):
        r = subprocess.run(["git", "-C", repo, "config", key],
                           capture_output=True, text=True)
        return r.stdout.strip()

    name, email = cfg("user.name"), cfg("user.email")
    if not email:
        sys.exit("Aucun user.email configuré : passe --email <email GitHub>.")
    if not name:
        name = email.split("@")[0]

    # Reprendre la branche existante si elle a déjà des commits
    has_head = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "-q", branch],
                              capture_output=True).returncode == 0

    stream = []
    log_lines = []
    first = True
    for day, n in days:
        base = int(dt.datetime(day.year, day.month, day.day, 12).timestamp())
        for i in range(n):
            ts = base + i * 60
            log_lines.append(f"{day.isoformat()} #{i + 1}")
            content = "\n".join(log_lines) + "\n"
            msg = f"waka waka {day.isoformat()} #{i + 1}"
            stream.append(f"commit refs/heads/{branch}")
            stream.append(f"author {name} <{email}> {ts} +0000")
            stream.append(f"committer {name} <{email}> {ts} +0000")
            stream.append(f"data {len(msg.encode())}\n{msg}")
            if first and has_head:
                stream.append(f"from refs/heads/{branch}^0")
            first = False
            stream.append(f"M 644 inline pacman.log")
            stream.append(f"data {len(content.encode())}\n{content}")
            stream.append("")

    data = "\n".join(stream).encode()
    subprocess.run(["git", "-C", repo, "fast-import", "--quiet"], input=data, check=True)
    git(repo, "checkout", "-q", "-f", branch)
    print(f"Terminé ✔  {len(log_lines)} commits créés sur la branche {branch}")


def main():
    p = argparse.ArgumentParser(description="Pac-Man dans le graphe GitHub")
    p.add_argument("--repo", help="Dossier du dépôt git (créé si absent)")
    p.add_argument("--year", type=int, help="Année ciblée (défaut : 52 dernières semaines)")
    p.add_argument("--ghosts", type=int, default=4, help="Nombre de fantômes (défaut 4)")
    p.add_argument("--name", help="git user.name pour ce dépôt")
    p.add_argument("--email", help="git user.email (doit correspondre à ton compte GitHub)")
    p.add_argument("--branch", default="main")
    p.add_argument("--preview", action="store_true", help="Afficher le motif sans rien créer")
    a = p.parse_args()

    pattern = build_pattern(n_ghosts=a.ghosts)
    start = start_date(a.year)
    days = pixels_to_days(pattern, start)

    preview(pattern)
    print(f"Début : {start} (dimanche) — {len(days)} jours, "
          f"{sum(n for _, n in days)} commits")

    if a.preview:
        return
    if not a.repo:
        sys.exit("Indique --repo (ou utilise --preview).")
    make_commits(a.repo, days, a.name, a.email, a.branch)
    print(f"Pousse ensuite :  cd {a.repo} && git remote add origin <url> && git push -u origin {a.branch}")


if __name__ == "__main__":
    main()
