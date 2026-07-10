# ----------{ moveShoot }----------

# -----< Libraries >-----

import sys
import socket
import threading
import json
import time
import math
import random
import pygame

# -----< Constants >-----

WIDTH, HEIGHT = 800, 600
FPS = 60
PORT = 55555

COLOR_BG = (20, 20, 30)
COLOR_PANEL = (40, 44, 52)
COLOR_TEXT = (240, 240, 240)
COLOR_PRIMARY = (74, 144, 226)
COLOR_ACCENT = (46, 204, 113)
COLOR_WALL = (149, 165, 166)

COLOR_SELF = (52, 152, 219)
COLOR_ENEMY = (231, 76, 60)
COLOR_HP_BG = (60, 20, 20)

# -----< Network Functions >-----

def encode_msg(data):
    body = json.dumps(data).encode('utf-8')
    header = f"{len(body):06d}".encode('utf-8')
    return header + body

def read_msg(sock):
    try:
        header = sock.recv(6).decode('utf-8')
        if not header: return None
        body_len = int(header)
        chunks = []
        bytes_recvd = 0
        while bytes_recvd < body_len:
            chunk = sock.recv(min(body_len - bytes_recvd, 2048))
            if not chunk: return None
            chunks.append(chunk)
            bytes_recvd += len(chunk)
        return json.loads(b''.join(chunks).decode('utf-8'))
    except:
        return None

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"

def ip_to_code(ip):
    try:
        ip_int = int.from_bytes(socket.inet_aton(ip), 'big')
        return f"{ip_int:010d}"
    except:
        return "0000000000"

def code_to_ip(code):
    try:
        if len(code) != 10 or not code.isdigit(): return "127.0.0.1"
        return socket.inet_ntoa(int(code).to_bytes(4, 'big'))
    except:
        return "127.0.0.1"

def line_intersection(p1, p2, p3, p4):
    x1, y1 = p1; x2, y2 = p2
    x3, y3 = p3; x4, y4 = p4
    denom = (y4-y3)*(x2-x1) - (x4-x3)*(y2-y1)
    if denom == 0: return False
    ua = ((x4-x3)*(y1-y3) - (y4-y3)*(x1-x3)) / denom
    ub = ((x2-x1)*(y1-y3) - (y2-y1)*(x1-x3)) / denom
    return 0 <= ua <= 1 and 0 <= ub <= 1

# -----< Game Class >-----

class Main_Class:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("moveShoot")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("Arial", 20)
        self.title_font = pygame.font.SysFont("Arial", 40)
        self._text_cache = {}
        self.reset_state()
        
    def reset_state(self):
        self.state = "MENU"
        self.role = None
        self.player_name = ""
        self.input_code = ""
        self.join_error = ""
        self.active_input = "NAME"
        self.room_code = ""
        
        self.server_sock = None
        self.client_sock = None
        self.is_running_net = False
        self.clients_dict = {}
        self.my_id = None
        
        self.players = {}
        self.bullets = []
        self.winner_name = ""
        self.win_time = 0
        
        self.walls = [
            ((200, 150), (600, 150)),
            ((200, 450), (600, 450)),
            ((150, 200), (150, 400)),
            ((650, 200), (650, 400)),
            ((350, 300), (450, 300))
        ]
        self.shoot_cooldown = 0

    def return_to_menu(self, keep_name=False, keep_error=False):
        player_name = self.player_name if keep_name else ""
        join_error = self.join_error if keep_error else ""
        self.reset_state()
        self.player_name = player_name
        self.join_error = join_error
        self.active_input = "NAME" if keep_name else "CODE"

    def get_text_surface(self, font, text, color):
        key = (id(font), text, color)
        surf = self._text_cache.get(key)
        if surf is None:
            surf = font.render(text, True, color)
            self._text_cache[key] = surf
        return surf

    def send_to_clients(self, payload, connections=None):
        if connections is None:
            connections = list(self.clients_dict)
        if not connections:
            return
        msg = encode_msg(payload)
        for conn in connections:
            try:
                conn.sendall(msg)
            except:
                pass
        
# -----< Server Operations >-----

    def start_server(self):
        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.server_sock.bind(('0.0.0.0', PORT))
            self.server_sock.listen(5)
            self.is_running_net = True
            threading.Thread(target=self.accept_connections, daemon=True).start()
        except Exception as e:
            print("Server bind error:", e)

    def accept_connections(self):
        while self.is_running_net:
            try:
                conn, addr = self.server_sock.accept()
                threading.Thread(target=self.handle_client_session, args=(conn,), daemon=True).start()
            except:
                break

    def handle_client_session(self, conn):
        client_id = str(random.randint(100000, 999999))
        join_msg = read_msg(conn)
        if not join_msg or join_msg.get('type') != 'JOIN':
            conn.close()
            return
        c_name = join_msg.get('name', 'Anonymous')
        self.clients_dict[conn] = {'id': client_id, 'name': c_name}
        conn.sendall(encode_msg({'type': 'WELCOME', 'id': client_id}))
        self.broadcast_lobby_update()
        while self.is_running_net:
            msg = read_msg(conn)
            if not msg: break
            if msg['type'] == 'ACTION' and self.state == "GAME":
                p = self.players.get(client_id)
                if p and p['alive']:
                    p['x'] = msg['x']
                    p['y'] = msg['y']
                    p['angle'] = msg['angle']
                    p['rad'] = math.radians(msg['angle'])
                    if msg.get('shoot'):
                        vx = math.cos(math.radians(p['angle'])) * 7
                        vy = -math.sin(math.radians(p['angle'])) * 7
                        self.bullets.append({'owner': client_id, 'x': p['x'], 'y': p['y'], 'vx': vx, 'vy': vy})           
        conn.close()
        if conn in self.clients_dict: del self.clients_dict[conn]
        if client_id in self.players: del self.players[client_id]
        self.broadcast_lobby_update()

    def broadcast_lobby_update(self):
        lobby_data = {'host': self.player_name, 'clients': [c['name'] for c in self.clients_dict.values()]}
        self.lobby_data = lobby_data
        self.send_to_clients({'type': 'LOBBY_UPDATE', 'data': lobby_data})

    def notify_clients_host_left(self):
        connections = list(self.clients_dict)
        self.send_to_clients({'type': 'HOST_LEFT'}, connections)
        for conn in connections:
            try:
                conn.close()
            except:
                pass
        self.clients_dict.clear()

    def broadcast_game_state(self):
        players = self.players
        bullets = self.bullets
        walls = self.walls
        player_items = tuple(players.items())
        send_to_clients = self.send_to_clients
        alive_players = [p for _, p in player_items if p['alive']]
        if len(players) > 1 and len(alive_players) <= 1 and self.state == "GAME":
            self.state = "WINNER"
            self.winner_name = alive_players[0]['name'] if alive_players else "Nobody"
            self.win_time = time.time()
            send_to_clients({'type': 'END', 'winner': self.winner_name})
            return
        next_bullets = []
        for b in bullets:
            nx = b['x'] + b['vx']
            ny = b['y'] + b['vy']
            if not (0 <= nx <= WIDTH and 0 <= ny <= HEIGHT): continue
            hit_wall = False
            for w in walls:
                if line_intersection((b['x'], b['y']), (nx, ny), w[0], w[1]):
                    hit_wall = True; break
            if hit_wall: continue
            hit_player = False
            for pid, p in player_items:
                if p['alive'] and pid != b['owner']:
                    dx = nx - p['x']
                    dy = ny - p['y']
                    if dx * dx + dy * dy < 256:
                        p['hp'] -= 10
                        if p['hp'] <= 0:
                            p['hp'] = 0
                            p['alive'] = False
                        hit_player = True
                        break
            if hit_player: continue
            b['x'], b['y'] = nx, ny
            next_bullets.append(b)
        self.bullets = next_bullets
        state_pack = {'type': 'STATE', 'players': players, 'bullets': self.bullets}
        send_to_clients(state_pack)

# -----< Client Operations >-----

    def connect_to_host(self):
        self.client_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.client_sock.settimeout(3.0)
        target_ip = code_to_ip(self.input_code)
        try:
            self.client_sock.connect((target_ip, PORT))
            self.client_sock.settimeout(None)
            self.client_sock.sendall(encode_msg({'type': 'JOIN', 'name': self.player_name}))
            threading.Thread(target=self.client_listen, daemon=True).start()
            self.state = "LOBBY"
            self.join_error = ""
            return True
        except Exception as e:
            print("Failed connection to Host:", e)
            try:
                self.client_sock.close()
            except:
                pass
            self.client_sock = None
            self.role = None
            self.state = "MENU"
            self.active_input = "CODE"
            self.input_code = ""
            self.join_error = "Incorrect join code. Please try again."
            return False

    def client_listen(self):
        while True:
            msg = read_msg(self.client_sock)
            if not msg: break
            if msg['type'] == 'WELCOME':
                self.my_id = msg['id']
            elif msg['type'] == 'LOBBY_UPDATE':
                self.lobby_data = msg['data']
            elif msg['type'] == 'START':
                self.state = "GAME"
            elif msg['type'] == 'STATE':
                self.players = msg['players']
                self.bullets = msg['bullets']
            elif msg['type'] == 'END':
                self.state = "WINNER"
                self.winner_name = msg['winner']
                self.win_time = time.time()
            elif msg['type'] == 'HOST_LEFT':
                self.client_sock = None
                self.return_to_menu(keep_name=True, keep_error=False)
                return
        self.client_sock.close()
        self.client_sock = None
        if self.role == "CLIENT":
            self.return_to_menu(keep_name=True, keep_error=False)

# -----< UI Interactive Render Components >-----

    def draw_button(self, text, rect, active_color, inactive_color):
        mouse = pygame.mouse.get_pos()
        click = pygame.mouse.get_pressed()
        is_hovered = rect.collidepoint(mouse)
        color = active_color if is_hovered else inactive_color
        pygame.draw.rect(self.screen, color, rect, border_radius=6)
        txt_surf = self.get_text_surface(self.font, text, COLOR_TEXT)
        self.screen.blit(txt_surf, (rect.x + (rect.width - txt_surf.get_width())//2, rect.y + (rect.height - txt_surf.get_height())//2))
        return is_hovered and click[0]

    def render_menu(self, events):
        self.screen.fill(COLOR_BG)
        title = self.get_text_surface(self.title_font, "moveShoot", COLOR_PRIMARY)
        self.screen.blit(title, ((WIDTH - title.get_width())//2, 60))
        for ev in events:
            if ev.type == pygame.MOUSEBUTTONDOWN:
                if pygame.Rect(280, 180, 240, 44).collidepoint(ev.pos): self.active_input = "NAME"
                if pygame.Rect(280, 260, 240, 44).collidepoint(ev.pos): self.active_input = "CODE"
            if ev.type == pygame.KEYDOWN:
                if self.active_input == "NAME":
                    if ev.key == pygame.K_BACKSPACE: self.player_name = self.player_name[:-1]
                    elif len(self.player_name) < 12 and ev.unicode.isalnum(): self.player_name += ev.unicode
                elif self.active_input == "CODE":
                    if ev.key == pygame.K_BACKSPACE: self.input_code = self.input_code[:-1]
                    elif len(self.input_code) < 10 and ev.unicode.isdigit(): self.input_code += ev.unicode
        pygame.draw.rect(self.screen, COLOR_PANEL if self.active_input != "NAME" else COLOR_PRIMARY, (280, 180, 240, 44), 2)
        pygame.draw.rect(self.screen, COLOR_PANEL if self.active_input != "CODE" else COLOR_PRIMARY, (280, 260, 240, 44), 2)
        name_lbl = self.get_text_surface(self.font, f"Name: {self.player_name}", COLOR_TEXT)
        code_lbl = self.get_text_surface(self.font, f"Join Code: {self.input_code}", COLOR_TEXT)
        self.screen.blit(name_lbl, (292, 193)); self.screen.blit(code_lbl, (292, 273))
        if self.join_error:
            err_lbl = self.get_text_surface(self.font, self.join_error, (231, 76, 60))
            self.screen.blit(err_lbl, (280, 315))
        if self.player_name.strip():
            if self.draw_button("HOST GAME", pygame.Rect(230, 360, 140, 45), COLOR_PRIMARY, COLOR_PANEL):
                self.role = "HOST"
                self.my_id = "HOST_MAIN"
                self.room_code = ip_to_code(get_local_ip())
                self.lobby_data = {'host': self.player_name, 'clients': []}
                self.state = "LOBBY"
                self.start_server()
                time.sleep(0.2)
            if self.draw_button("JOIN GAME", pygame.Rect(430, 360, 140, 45), COLOR_ACCENT, COLOR_PANEL):
                self.role = "CLIENT"
                self.connect_to_host()
                time.sleep(0.2)

    def render_lobby(self):
        self.screen.fill(COLOR_BG)
        box_rect = pygame.Rect(150, 50, 500, 500)
        pygame.draw.rect(self.screen, COLOR_PANEL, box_rect, border_radius=12)
        title = self.get_text_surface(self.title_font, "GAME LOBBY", COLOR_TEXT)
        self.screen.blit(title, (WIDTH//2 - title.get_width()//2, 70))
        if self.role == "HOST":
            lbl = self.get_text_surface(self.font, f"Your Match Code: {self.room_code}", COLOR_PRIMARY)
            self.screen.blit(lbl, (WIDTH//2 - lbl.get_width()//2, 130))
        curr_y = 190
        host_lbl = self.get_text_surface(self.font, f"[Host] {self.lobby_data.get('host', '')}", COLOR_ACCENT)
        self.screen.blit(host_lbl, (200, curr_y))
        client_names = self.lobby_data.get('clients', [])
        for client in client_names:
            curr_y += 30
            c_lbl = self.get_text_surface(self.font, f"[Client] {client}", COLOR_TEXT)
            self.screen.blit(c_lbl, (200, curr_y))
        if self.role == "HOST" and not client_names:
            empty_lbl = self.get_text_surface(self.font, "Waiting for players to join...", COLOR_TEXT)
            self.screen.blit(empty_lbl, (200, curr_y + 30))
        if self.role == "HOST":
            if self.draw_button("START MATCH", pygame.Rect(320, 470, 160, 45), COLOR_ACCENT, COLOR_BG):
                self.players[self.my_id] = {'name': self.player_name, 'x': 150, 'y': 150, 'angle': 0, 'rad': 0.0, 'hp': 100, 'alive': True}
                idx = 1
                for conn, info in self.clients_dict.items():
                    spawn_positions = [(650, 150), (150, 450), (650, 450), (400, 200)]
                    pos = spawn_positions[idx % len(spawn_positions)]
                    self.players[info['id']] = {'name': info['name'], 'x': pos[0], 'y': pos[1], 'angle': 0, 'rad': 0.0, 'hp': 100, 'alive': True}
                    idx += 1                
                for conn in self.clients_dict.keys():
                    try: conn.sendall(encode_msg({'type': 'START'}))
                    except: pass
                self.state = "GAME"

    def process_game_inputs(self):
        if not self.my_id or self.my_id not in self.players: return
        me = self.players[self.my_id]
        if not me['alive']: return
        keys = pygame.key.get_pressed()
        dx, dy = 0, 0
        if keys[pygame.K_a] or keys[pygame.K_LEFT]: dx = -3
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]: dx = 3
        if keys[pygame.K_w] or keys[pygame.K_UP]: dy = -3
        if keys[pygame.K_s] or keys[pygame.K_DOWN]: dy = 3
        mx, my = pygame.mouse.get_pos()
        rad = math.atan2(-(my - me['y']), mx - me['x'])
        angle = math.degrees(rad) % 360
        nx, ny = me['x'] + dx, me['y'] + dy
        if 15 <= nx <= WIDTH - 15: me['x'] = nx
        if 15 <= ny <= HEIGHT - 15: me['y'] = ny
        me['angle'] = angle
        me['rad'] = rad
        shoot_act = False
        if self.shoot_cooldown > 0: self.shoot_cooldown -= 1
        if keys[pygame.K_SPACE] and self.shoot_cooldown == 0:
            shoot_act = True
            self.shoot_cooldown = 15
        if self.role == "CLIENT":
            try:
                self.client_sock.sendall(encode_msg({'type': 'ACTION', 'x': me['x'], 'y': me['y'], 'angle': me['angle'], 'shoot': shoot_act}))
            except: pass
        elif self.role == "HOST" and shoot_act:
            vx = math.cos(math.radians(angle)) * 7
            vy = -math.sin(math.radians(angle)) * 7
            self.bullets.append({'owner': self.my_id, 'x': me['x'], 'y': me['y'], 'vx': vx, 'vy': vy})

    def draw_game_arena(self):
        self.screen.fill(COLOR_BG)
        for w in self.walls:
            pygame.draw.line(self.screen, COLOR_WALL, w[0], w[1], 5)
        for b in self.bullets:
            bullet_color = COLOR_SELF if b['owner'] == self.my_id else COLOR_ENEMY
            pygame.draw.circle(self.screen, bullet_color, (int(b['x']), int(b['y'])), 4)
        for pid, p in self.players.items():
            if not p['alive']: continue
            is_me = (pid == self.my_id)
            current_team_color = COLOR_SELF if is_me else COLOR_ENEMY
            rad = p.get('rad', math.radians(p['angle']))
            p1 = (p['x'] + math.cos(rad)*15, p['y'] - math.sin(rad)*15)
            p2 = (p['x'] + math.cos(rad + 2.5)*12, p['y'] - math.sin(rad + 2.5)*12)
            p3 = (p['x'] + math.cos(rad - 2.5)*12, p['y'] - math.sin(rad - 2.5)*12)
            pygame.draw.polygon(self.screen, current_team_color, [p1, p2, p3])
            hp_bar_w = 40
            hp_w = int(hp_bar_w * (p['hp'] / 100))
            pygame.draw.rect(self.screen, COLOR_HP_BG, (p['x'] - 20, p['y'] - 28, hp_bar_w, 5))
            pygame.draw.rect(self.screen, current_team_color, (p['x'] - 20, p['y'] - 28, hp_w, 5))
            name_txt = self.get_text_surface(self.font, p['name'], COLOR_TEXT)
            self.screen.blit(name_txt, (p['x'] - name_txt.get_width()//2, p['y'] - 48))

    def run(self):
        while True:
            events = pygame.event.get()
            for ev in events:
                if ev.type == pygame.QUIT:
                    self.is_running_net = False
                    if self.role == "HOST":
                        self.notify_clients_host_left()
                    if self.server_sock:
                        self.server_sock.close()
                    if self.client_sock:
                        self.client_sock.close()
                    pygame.quit(); sys.exit()
            if self.state == "MENU":
                self.render_menu(events)
            elif self.state == "LOBBY":
                self.render_lobby()
            elif self.state == "GAME":
                self.process_game_inputs()
                if self.role == "HOST":
                    self.broadcast_game_state()
                self.draw_game_arena()
            elif self.state == "WINNER":
                self.screen.fill(COLOR_BG)
                w_txt = self.get_text_surface(self.title_font, f"WINNER: {self.winner_name}", COLOR_ACCENT)
                self.screen.blit(w_txt, (WIDTH//2 - w_txt.get_width()//2, HEIGHT//2 - 20))
                remaining = max(0, 10.0 - (time.time() - self.win_time))
                t_txt = self.get_text_surface(self.font, f"Returning to main menu in {remaining:0.1f}s", COLOR_TEXT)
                self.screen.blit(t_txt, (WIDTH//2 - t_txt.get_width()//2, HEIGHT//2 + 25))
                if remaining <= 0:
                    if self.server_sock: self.server_sock.close()
                    if self.client_sock: self.client_sock.close()
                    self.reset_state()
            pygame.display.flip()
            self.clock.tick(FPS)

# -----< Main Function >-----

if __name__ == "__main__":
    Main_Class().run()