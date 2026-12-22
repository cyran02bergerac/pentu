# 🎿 Pentu — Puy-Saint-Vincent (1400–2700 m)

Prototype de jeu de ski & montagne ouverte 3D dans le navigateur (inspiré de *Steep*), basé sur le massif de **Puy-Saint-Vincent** (Hautes-Alpes / Écrins) modélisé en formes primitives dans **Blender**, avec **2 télécabines (les œufs)**, **4 motoneiges**, **mode à pied** et **physique newtonienne**.

## ▶️ Jouer en ligne

👉 **[Lancer Pentu — Puy-Saint-Vincent](https://cyran02bergerac.github.io/pentu/)**

*(Lien direct : [`mountain-park.html`](https://cyran02bergerac.github.io/pentu/mountain-park.html))*

## 👥 Multijoueur Peer-to-Peer (jusqu'à 6 joueurs)

- Clique sur **`👥 Multi (1/6)`** en haut à droite → **`+ Créer un salon (Max 6)`**.
- Partage le **lien d'invitation** (`?room=PSV-XXXX`) ou fais scanner le **QR Code** affiché : tes amis rejoignent directement ta session en WebRTC P2P sans serveur !
- Jusqu'à **6 joueurs simultanés** avec couleurs de veste distinctes, pseudos flottants, synchro des motoneiges/tricks/télécabines et bouton **`TP`** pour te téléporter directement près d'un ami sur la montagne.

## 🏔️ Secteurs du massif (1400 m → 2700 m)

- **PSV 1400 · Village Bas** : point de départ à pied au milieu de la forêt de mélèzes, chalets, **3 motoneiges** et départ des **Œufs Express 1400 → La Pendine 2700 m**.
- **PSV 1600 · Front de Neige** : cœur de station, résidences, **1 motoneige** et départ des **Œufs Crête des Bans 1600 → 2278 m**.
- **PSV 1800 · Les Prés** : terrasse intermédiaire sur le flanc droit.
- **Secteur 2000 m** : **Snowpark 2000** (tables + rails/boxes), **Boardercross / Halfpipe** et piste bleue **Les Rhodos**.
- **Crête des Bans (2278 m)** : épaule panoramique et gros Big Air.
- **La Pendine (2700 m)** : sommet emblématique, face noire et freeride face aux sommets des Écrins.

## 🎮 Commandes (AZERTY / QWERTY / Flèches)

| Touche | Action |
| --- | --- |
| `Z` / `Q` / `S` / `D` (ou `W`/`A`/`S`/`D` ou Flèches) | Marcher / Carve & Spin / Conduire la motoneige |
| `F` | Interagir : **Prendre les Œufs** / **Monter ou descendre Motoneige** |
| `X` | Basculer **Mode À pied ↔ Mode Ski** (chausser / déchausser) |
| `Espace` | Sauter (instantané, maintenir = plus haut) / **Turbo Télécabine** |
| `Shift` / `E` | Sprint (à pied) · **Grab** (ski en l'air) · **Turbo** (motoneige) |
| `S` / `↓` en l'air | Backflip (`Z` relâché puis ré-appuyé en l'air = Frontflip) |
| `1` `2` `3` `4` `5` | Téléportation rapide (`PSV 1400` / `PSV 1600` / `Snowpark 2000` / `Crête des Bans` / `La Pendine 2700`) |
| `R` | Respawn à la zone active |
| `C` | Changer de caméra (Chase / Steep proche / GoPro FPV) |
| `Tab` | Panneau **Physique Newton** en temps réel |
| `M` | Couper / activer le son |

## 🧊 Modifier la montagne dans Blender

- **Fichier source :** [`blender/mountain.blend`](blender/mountain.blend) (`Terrain_PSV`, `Remontees_Mecaniques`, `Villages_Et_Park`, `Spawns_Meta`)
- **Export utilisé par le jeu :** [`assets/mountain.glb`](assets/mountain.glb)
- **Script générateur :** [`blender/generate_mountain.py`](blender/generate_mountain.py)

Si tu modifies `Mountain_Terrain` ou les `Kicker_*` dans `blender/mountain.blend` puis ré-exportes en `assets/mountain.glb` (*Format: glTF Binary (.glb), +Y Up, Custom Properties activé*), la physique de Pentu recalcule automatiquement les collisions depuis ton mesh Blender.
