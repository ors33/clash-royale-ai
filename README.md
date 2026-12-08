# Clash Royale AI

Prototype Python d'un agent de vision et de décision pour Clash Royale. Le backend et le tableau de bord tournent dans GitHub Codespaces ; le jeu tourne sur un appareil Android ou un émulateur externe. Un relais ADB transmet les captures d'écran au backend par WebSocket.

> **État réel de cette V1 :** le backend, le moteur local, le dashboard, la calibration par templates, le relais ADB et les tests sont fournis. La reconnaissance des cartes et unités nécessite de créer des templates depuis tes propres captures. Aucun modèle de détection Clash Royale pré-entraîné n'est inclus.

## Fonctionnalités

- Import d'une capture et analyse OpenCV.
- Enregistrement de templates de cartes et de troupes en traçant un rectangle sur l'image.
- Moteur de décision local : correspondance de rôles, coût d'élixir et choix d'un contre.
- Calcul d'un point de placement en coordonnées normalisées.
- API FastAPI et tableau de bord web.
- Relais ADB externe, en lecture seule par défaut.
- Intégration facultative de Gemini Decision 1 pour départager des options proches.
- Protection des routes d'analyse et du relais par un token privé.

## Démarrer dans GitHub Codespaces

Ouvre ce dépôt, clique sur **Code → Codespaces → Create codespace on main**. Le devcontainer racine installe Python et Tesseract et transfère le port 8000.

Dans le terminal :

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Génère un token privé :

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Colle-le dans `.env` comme valeur de `BRIDGE_TOKEN`. Ne publie jamais ce token et ne le committe pas.

Démarre le serveur :

```bash
python -m uvicorn clash_agent.server:app --app-dir src --host 0.0.0.0 --port 8000
```

Ouvre le port 8000. Le tableau de bord est à la racine du port ; `/health` vérifie le serveur. Saisis ton `BRIDGE_TOKEN` dans le tableau de bord avant d'utiliser l'analyse, le moteur manuel ou l'enregistrement de templates.

Pour les essais du dashboard seul, garde le port privé. Pour connecter un relais qui tourne sur un autre ordinateur, tu peux temporairement mettre le port sur **Public** ; les routes d'analyse et le WebSocket restent protégés par le token. Ne partage jamais une URL qui contient le token et repasse le port en Private à la fin de l'essai.

## Relier le jeu via ADB

Codespaces ne fournit pas un émulateur Android accéléré avec accès à l'appareil local. L'émulateur ou le téléphone doit tourner sur une machine externe. Sur cette machine, installe Android Platform Tools et Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r bridge/requirements.txt
adb devices
```

Connecte le téléphone ou l'émulateur à ADB (USB ou ADB over Wi‑Fi). Dans l'onglet **Ports** de Codespaces, copie l'URL HTTPS du port 8000 et remplace son préfixe `https://` par `wss://`. Lance ensuite le bridge :

```bash
python bridge/adb_bridge.py \
  --server 'wss://TON-CODESPACE-8000.app.github.dev/ws/bridge?token=TON_TOKEN' \
  --serial '127.0.0.1:5555' \
  --fps 2
```

Le bridge est en lecture seule par défaut : il transmet les images et affiche la décision recommandée, sans toucher à l'écran.

Après calibration, pour un test contrôlé des taps ADB, l'option `--allow-actions` doit être ajoutée explicitement :

```bash
python bridge/adb_bridge.py --server 'wss://TON-CODESPACE-8000.app.github.dev/ws/bridge?token=TON_TOKEN' --serial '127.0.0.1:5555' --fps 2 --allow-actions
```

Vérifie les coordonnées sur des captures et garde d'abord le mode lecture seule. La détection et le placement de cette V1 sont expérimentaux.

## Calibrer la vision

1. Dans le dashboard, importe une capture d'écran verticale et nette.
2. Trace un rectangle autour de l'illustration d'une carte ou du sprite d'une troupe.
3. Choisis la catégorie `cards` ou `troops` et un identifiant connu, par exemple `mini_pekka` ou `giant`.
4. Enregistre le template.

Les templates sont enregistrés dans `templates/cards/` et `templates/troops/`. Ils ne sont pas inclus dans Git par défaut. Le template matching est sensible aux animations, zooms, effets, niveaux de carte et changements de perspective : prévois plusieurs captures ou un futur modèle entraîné sur tes propres images.

Les coordonnées de l'arène, de la main, de l'élixir et de la zone de déploiement se règlent dans `config/settings.yaml`.

## Gemini Decision 1 (facultatif)

Le moteur local fonctionne sans Google API. Pour activer le départage distant :

```env
GEMINI_API_KEY=ta-cle-google-ai-studio
GEMINI_DECISION_ENABLED=true
GEMINI_MODEL=gemini-decision-1
```

Installe la dépendance facultative :

```bash
pip install "google-genai>=3.2.0"
```

Le code ne sollicite le modèle que lorsque plusieurs candidats sont proches. Il ne fait pas un appel API à chaque capture. Voir la présentation officielle : https://blog.google/innovation-and-ai/technology/developers-tools/gemini-decisions-api/

## Tests

```bash
pip install -r requirements-dev.txt
python -m compileall -q src tests bridge
python -m pytest -q
```

GitHub Actions exécute ces vérifications sur `main`.

## API

- `GET /health` — santé du serveur.
- `POST /api/analyze` — analyse d'une image multipart ; header `Authorization: Bearer <BRIDGE_TOKEN>`.
- `POST /api/decide` — décision à partir d'un état JSON ; même authentification.
- `POST /api/templates` — enregistrement d'un template ; même authentification.
- `WS /ws/bridge?token=...` — réception des captures JPEG/PNG depuis le bridge ADB.

Exemple pour `POST /api/decide` :

```json
{
  "hand_cards": ["mini_pekka", "fireball", "bats", "tesla"],
  "enemy_units": [{"label": "giant", "x": 0.52, "y": 0.42}],
  "elixir": 6
}
```

## Limites connues

- Pas d'émulateur Android hébergé dans Codespaces : le relais ADB s'exécute sur une machine qui voit l'appareil.
- Pas de détecteur pré-entraîné dédié à Clash Royale : les templates doivent être créés à partir de captures.
- La lecture de l'élixir via Tesseract dépend du cadrage et peut échouer ; le moteur adopte alors un budget prudent de 4.
- Le placement est heuristique, pas un calcul optimal validé.
- L'intégration ADB et les coordonnées ne sont pas validées sur un match réel.
