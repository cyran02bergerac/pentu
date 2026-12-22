# 🎿 Pentu — Mountain Park

Prototype de jeu de ski & montagne ouverte 3D dans le navigateur (inspiré de *Steep*), avec **montagne modélisée dans Blender**, **télécabine (les œufs)**, **motoneiges**, **mode à pied** et **physique newtonienne**.

## ▶️ Jouer en ligne

👉 **[Lancer Pentu — Mountain Park](https://cyran02bergerac.github.io/pentu/)**

*(Lien direct : [`mountain-park.html`](https://cyran02bergerac.github.io/pentu/mountain-park.html))*

## 🏔️ Boucle de jeu

1. **Départ au Village Bas (à pied)** devant la gare de télécabine, le chalet et le parking des motoneiges.
2. **Pour monter :**
   - **Prends les Œufs (Télécabine)** (`F` près de la gare verte) pour monter jusqu'au sommet en profitant de la vue (maintiens `Espace` pour accélérer la cabine, ou `F` pour sauter en cours de route !).
   - **Ou conduis une Motoneige** (`F` près d'une des 3 motoneiges garées en bas) pour grimper **n'importe où** sur la montagne, même hors-piste (`Shift` = Turbo), puis descends (`F`) où tu veux.
3. **Pour descendre :** appuie sur **`X`** pour chausser / déchausser tes skis (ou profite de la descente automatique à la sortie du sommet) et enchaîne le **Snowpark**, le **Big Air**, les **Rails** et le **Halfpipe** !

## 🎮 Commandes (AZERTY / QWERTY / Flèches)

| Touche | Action |
| --- | --- |
| `Z` / `Q` / `S` / `D` (ou `W`/`A`/`S`/`D` ou Flèches) | Marcher / Carve & Spin / Conduire la motoneige |
| `F` | Interagir : **Prendre les Œufs** / **Monter ou descendre Motoneige** |
| `X` | Basculer **Mode À pied ↔ Mode Ski** (chausser / déchausser) |
| `Espace` | Sauter (instantané, maintenir = plus haut) / **Turbo Télécabine** |
| `Shift` / `E` | Sprint (à pied) · **Grab** (ski en l'air) · **Turbo** (motoneige) |
| `S` / `↓` en l'air | Backflip (`Z` relâché puis ré-appuyé en l'air = Frontflip) |
| `1` `2` `3` `4` `5` | Téléportation rapide (Village Bas / Sommet / Snowpark / Big Air / Halfpipe) |
| `R` | Respawn à la zone active |
| `C` | Changer de caméra (Chase / Steep proche / GoPro FPV) |
| `Tab` | Panneau **Physique Newton** en temps réel (gravité, pop, accroche, friction) |
| `M` | Couper / activer le son |

## 🧊 Modifier la montagne dans Blender

La map du jeu provient directement de Blender :

- **Fichier source :** [`blender/mountain.blend`](blender/mountain.blend) (Collections `Terrain`, `Gondola`, `Park_Props`, `Spawns_Meta`)
- **Export utilisé par le jeu :** [`assets/mountain.glb`](assets/mountain.glb)
- **Script générateur :** [`blender/generate_mountain.py`](blender/generate_mountain.py)

Si tu modifies `Mountain_Terrain` ou les `Kicker_*` dans `blender/mountain.blend` puis ré-exportes en `assets/mountain.glb` (*Format: glTF Binary (.glb), +Y Up, Custom Properties activé*), la physique de Pentu recalcule automatiquement les collisions directement depuis ton nouveau mesh Blender !
