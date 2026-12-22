# 🎿 Pentu — Puy-Saint-Vincent 1:1 (IGN RGE ALTI + OSM)

Prototype de jeu de ski & montagne ouverte 3D dans le navigateur (inspiré de *Steep*), reconstruit à l'**échelle réelle 1:1** (~4,4 km × 4,4 km, vraies altitudes **1400 m → 2749 m**) depuis les données officielles **IGN RGE ALTI** et **OpenStreetMap**, modélisé dans **Blender**, avec **multijoueur P2P (max 6 joueurs)**, **7 vraies remontées mécaniques**, **motoneiges 2 places à 170 km/h** à la station 1800, **mode passager** et **mode à pied**.

## ▶️ Jouer en ligne

👉 **[Lancer Pentu — Puy-Saint-Vincent 1:1](https://cyran02bergerac.github.io/pentu/)**

*(Lien direct : [`mountain-park.html`](https://cyran02bergerac.github.io/pentu/mountain-park.html))*

## 👥 Multijoueur Peer-to-Peer (jusqu'à 6 joueurs)

- Clique sur **`👥 Multi (1/6)`** → **`+ Créer un salon (Max 6)`**.
- Partage le **lien d'invitation** (`?room=PSV-XXXX`) ou fais scanner le **QR Code** généré.
- **Motoneige 2 places (Conducteur + Passager)** : en multijoueur, approche-toi de la motoneige d'un ami (même en mouvement !) et appuie sur **`F`** pour t'asseoir **en passager** derrière lui jusqu'à **170 km/h**, puis **`F`** à tout moment pour sauter en ski !
- Bouton **`TP`** dans la liste des joueurs pour te téléporter directement à côté d'un ami.

## 🏔️ Le vrai massif de Puy-Saint-Vincent (échelle 1:1)

- **Relief réel IGN RGE ALTI** (`data.geopf.fr`, exact au mètre près de 1400 m à 2749 m) + **95 vraies pistes** OpenStreetMap peintes sur la neige et balisées par couleur (vert, bleu, rouge, noir, snowpark).
- **7 vraies remontées jouables en Œufs (`F`)** : *Les Prés*, *Crête des Bans*, *Pendine*, *Bergerie*, *Escapade*, *Rocher Noir* et *TSF Lauzes* (`Espace` = Turbo en cabine).
- **Station 1800 (Les Prés) — Parking Motoneiges** : **4 motoneiges 2 places** capables de grimper n'importe où sur le massif et d'atteindre **170 km/h** avec `Shift` (Turbo).
- **Snowpark réel (~2290 m)** + kickers et rails sur le domaine.

## 🎮 Commandes (AZERTY / QWERTY / Flèches)

| Touche | Action |
| --- | --- |
| `Z` / `Q` / `S` / `D` (ou `W`/`A`/`S`/`D` ou Flèches) | Marcher / Carve & Spin / Conduire la motoneige |
| `F` | **Prendre les Œufs** / **Conduire ou monter en Passager Motoneige** / **Sauter en ski** |
| `X` | Basculer **Mode À pied ↔ Mode Ski** |
| `P` | Sortir / ranger le **Téléphone GPS** (plan des pistes + position live + amis + repère 3D) |
| `Espace` | Sauter (instantané, maintenir = plus haut) / **Turbo Télécabine** |
| `Shift` / `E` | Sprint (à pied) · **Grab** (ski en l'air) · **Turbo 170 km/h** (motoneige) |
| `S` / `↓` en l'air | Backflip (`Z` relâché puis ré-appuyé en l'air = Frontflip) |
| `1` `2` `3` `4` `5` | Téléportation (`PSV 1400` / `PSV 1600` / `PSV 1800 Motos` / `Snowpark` / `La Pendine`) |
| `R` | Respawn · `C` Caméra · `Tab` Physique Newton · `M` Son |

## 🧊 Pipeline Blender + IGN

- **Récupération données IGN + OSM :** [`blender/fetch_psv_ign.py`](blender/fetch_psv_ign.py)
- **Générateur Blender :** [`blender/generate_mountain.py`](blender/generate_mountain.py)
- **Scène éditable Blender :** [`blender/mountain.blend`](blender/mountain.blend)
- **Map exportée pour le jeu :** [`assets/mountain.glb`](assets/mountain.glb)
