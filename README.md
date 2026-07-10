# moveShoot

A fast-paced 2-player LAN shooter built with Python and Pygame. One player hosts the match, generates a join code from their local IP, and the other player joins the same game using that code. The game includes movement, aiming, shooting, health bars, obstacles, and a winner screen.

## Features

- Host or join a local multiplayer match
- Simple room-code based connection flow
- Real-time player movement and mouse aiming
- Shooting with cooldown
- Bullet collision with walls and players
- Health system and elimination
- Victory detection and auto return to menu
- Clean Pygame-based UI with lobby and game states

## How It Works

- The host starts the server locally on port `55555`
- The host’s local IP is converted into a 10-digit room code
- Other players enter that code to join the match
- The host controls game state and broadcasts updates to connected clients

## Requirements

- Python 3.x
- Pygame

Install dependency:

```bash
pip install pygame
```

### Can be downloaded from Release tab.
