import os
import sys
import uuid
import datetime
import json
import random
from flask import Flask, render_template_string, request
from flask_socketio import SocketIO, emit, disconnect

# --- НАСТРОЙКИ СЕРВЕРА ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'tr_messenger_secret_key_x100'
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

# --- ФАЙЛЫ ДАННЫХ ---
DB_FILE = 'users.json'
BAN_FILE = 'banned.json'

DEFAULT_USERS = {
    "Metadon": {"password": "522656", "role": "Owner"},
    "ARGEROVV": {"password": "522656", "role": "Sub-Owner"}
}

# --- ЗАГРУЗКА / СОХРАНЕНИЕ ---
def load_json(file, default):
    if not os.path.exists(file):
        with open(file, 'w', encoding='utf-8') as f:
            json.dump(default, f, indent=4)
        return default.copy()
    try:
        with open(file, 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return default.copy()

def save_json(file, data):
    with open(file, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4)

USERS_DB = load_json(DB_FILE, DEFAULT_USERS)
BANNED_DB = load_json(BAN_FILE, {'ips': [], 'devices': []})

# Кэш банов в памяти
BANNED_IPS = set(BANNED_DB['ips'])
BANNED_DEVICES = set(BANNED_DB['devices'])

# Списки состояния
MUTED_USERS = set()
CHAT_HISTORY = []
user_sessions = {} # sid -> {nick, role, ip, device_id}

# Состояние сервера
SERVER_STATE = {
    "status": "Online",  
    "chat_locked": False
}

# --- HTML СТРАНИЦА БАНА (Для IP бана) ---
BANNED_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>BANNED</title>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        body { background: #050000; color: red; display: flex; flex-direction: column; justify-content: center; align-items: center; height: 100vh; font-family: monospace; text-align: center; }
        h1 { font-size: 40px; border: 2px solid red; padding: 20px; text-shadow: 0 0 20px red; }
        p { color: #888; margin-top: 20px; }
    </style>
</head>
<body>
    <h1>ACCESS DENIED</h1>
    <p>YOUR IP IS BANNED FROM TR MESSENGER</p>
</body>
</html>
"""

# --- HTML ОСНОВНОГО САЙТА ---
PAGE_HTML = """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <title>TR MESSENGER</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;800&display=swap" rel="stylesheet">
    <script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.0.1/socket.io.js"></script>

    <style>
        :root {
            --glass-bg: rgba(5, 5, 5, 0.95);
            --glass-border: rgba(255, 255, 255, 0.08);
            --accent-red: #ff3333;
            --accent-gold: #ffd700;
            --accent-blue: #0088ff;
            --accent-green: #00cc44;
            --msg-bg: rgba(30, 30, 30, 0.6);
            --msg-me-bg: linear-gradient(135deg, rgba(255, 51, 51, 0.15), rgba(100, 0, 0, 0.3));
        }
        * { margin: 0; padding: 0; box-sizing: border-box; font-family: 'Inter', sans-serif; -webkit-tap-highlight-color: transparent; }
        
        body { background-color: #000; height: 100vh; height: 100dvh; width: 100vw; display: flex; justify-content: center; align-items: center; overflow: hidden; position: relative; color: white; }
        
        .liquid-bg { position: absolute; width: 100%; height: 100%; z-index: 0; overflow: hidden; background: #000; }
        .blob { position: absolute; border-radius: 50%; filter: blur(80px); opacity: 0.4; animation: float 10s infinite ease-in-out alternate; }
        .blob-1 { width: 350px; height: 350px; background: #600000; top: -50px; left: -50px; }
        .blob-2 { width: 300px; height: 300px; background: #900000; bottom: -50px; right: -50px; animation-delay: -5s; }
        @keyframes float { 0% { transform: translate(0, 0); } 100% { transform: translate(20px, 40px); } }

        .app-layout { position: relative; z-index: 10; display: flex; flex-direction: column; background: var(--glass-bg); backdrop-filter: blur(20px); width: 100%; height: 100%; }
        @media (min-width: 768px) { .app-layout { width: 450px; height: 85vh; border-radius: 24px; border: 1px solid var(--glass-border); box-shadow: 0 30px 60px rgba(0,0,0,0.8); } }

        /* Вход */
        #login-screen { position: absolute; top: 0; left: 0; width: 100%; height: 100%; display: flex; flex-direction: column; justify-content: center; align-items: center; z-index: 100; background: #050505; padding: 20px; }
        .login-box { width: 100%; max-width: 320px; text-align: center; }
        .login-title { font-size: 26px; font-weight: 800; color: var(--accent-red); margin-bottom: 30px; letter-spacing: 2px; text-shadow: 0 0 20px rgba(255,0,0,0.4); }
        .login-input { width: 100%; padding: 15px; margin-bottom: 15px; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); border-radius: 12px; color: white; font-size: 16px; outline: none; transition: 0.3s; }
        .login-input:focus { border-color: var(--accent-red); background: rgba(255,255,255,0.1); }
        .login-btn { width: 100%; padding: 15px; background: var(--accent-red); border: none; border-radius: 12px; color: white; font-weight: 700; font-size: 16px; cursor: pointer; transition: 0.2s; box-shadow: 0 0 15px rgba(255,0,0,0.3); }
        
        .toggle-link { margin-top: 15px; font-size: 12px; color: #888; cursor: pointer; text-decoration: underline; }
        .tg-link { display: block; margin-top: 20px; font-size: 13px; color: #0088cc; text-decoration: none; border: 1px solid rgba(0, 136, 204, 0.3); padding: 8px; border-radius: 8px; transition: 0.3s; }
        .tg-link:hover { background: rgba(0, 136, 204, 0.1); }

        .status-msg { margin-top: 15px; font-size: 13px; color: #666; font-weight: 600; }
        .error-msg { margin-top: 10px; color: #ff3333; font-size: 14px; min-height: 20px; }

        /* Чат */
        #chat-screen { display: none; flex-direction: column; height: 100%; }
        header { flex: 0 0 auto; padding: 15px 20px; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid rgba(255,255,255,0.05); background: rgba(0,0,0,0.3); }
        .header-title h1 { font-size: 16px; font-weight: 800; color: #fff; text-shadow: 0 0 15px rgba(255, 0, 0, 0.5); display: flex; align-items: center; gap: 8px; }
        .status-dot { width: 8px; height: 8px; border-radius: 50%; background: #0f0; box-shadow: 0 0 8px #0f0; display: inline-block; transition: 0.3s; }
        .header-title span { font-size: 10px; color: #888; text-transform: uppercase; letter-spacing: 1px; }

        .chat-area { flex: 1; overflow-y: auto; padding: 20px 15px; display: flex; flex-direction: column; scroll-behavior: smooth; }
        .chat-area::-webkit-scrollbar { width: 4px; }
        .chat-area::-webkit-scrollbar-thumb { background: #333; border-radius: 2px; }

        .msg-row { margin-bottom: 15px; display: flex; flex-direction: column; align-items: flex-start; max-width: 100%; animation: popIn 0.3s ease; position: relative; }
        .msg-row.me { align-items: flex-end; }
        @keyframes popIn { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }

        .sender { font-size: 11px; margin-bottom: 4px; margin-left: 5px; color: #888; display: flex; align-items: center; gap: 5px; }
        .msg-row.me .sender { flex-direction: row-reverse; margin-right: 5px; }

        .bubble { background: var(--msg-bg); padding: 12px 16px; border-radius: 18px; border-top-left-radius: 2px; color: #eee; font-size: 14px; max-width: 85%; border: 1px solid rgba(255,255,255,0.05); position: relative; word-wrap: break-word; }
        .msg-row.me .bubble { background: var(--msg-me-bg); border-color: rgba(255,50,50,0.2); border-top-left-radius: 18px; border-top-right-radius: 2px; text-align: left; }

        .admin-glow { background: rgba(60, 0, 0, 0.7) !important; border: 1px solid rgba(255, 50, 50, 0.5) !important; box-shadow: 0 0 15px rgba(255, 0, 0, 0.2) !important; }
        .sub-glow { background: rgba(60, 50, 0, 0.7) !important; border: 1px solid rgba(255, 215, 0, 0.5) !important; box-shadow: 0 0 15px rgba(255, 215, 0, 0.2) !important; color: #fff; }
        .adm-blue-glow { background: rgba(0, 30, 60, 0.7) !important; border: 1px solid rgba(0, 136, 255, 0.5) !important; box-shadow: 0 0 15px rgba(0, 136, 255, 0.2) !important; }
        .mod-green-glow { background: rgba(0, 60, 20, 0.7) !important; border: 1px solid rgba(0, 204, 68, 0.5) !important; box-shadow: 0 0 15px rgba(0, 204, 68, 0.2) !important; }
        .role-badge { font-size: 9px; font-weight: 800; padding: 2px 5px; border-radius: 4px; color: black; margin-left: 5px; }

        .img-preview { max-width: 100%; border-radius: 10px; margin-top: 5px; cursor: pointer; }
        .time { font-size: 10px; color: rgba(255,255,255,0.3); float: right; margin-left: 10px; margin-top: 5px; }

        .input-area { flex: 0 0 auto; padding: 15px; background: rgba(0,0,0,0.6); border-top: 1px solid rgba(255,255,255,0.05); display: flex; gap: 10px; align-items: center; padding-bottom: max(15px, env(safe-area-inset-bottom)); }
        .input-wrapper { flex: 1; background: rgba(255,255,255,0.05); border-radius: 30px; padding: 12px 18px; display: flex; align-items: center; }
        input { width: 100%; background: transparent; border: none; outline: none; color: white; font-size: 15px; }
        .send-btn { width: 48px; height: 48px; border-radius: 50%; background: linear-gradient(135deg, #ff3333, #990000); border: none; color: white; display: flex; align-items: center; justify-content: center; font-size: 18px; cursor: pointer; }

        #admin-modal { display: none; position: absolute; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.95); z-index: 200; padding: 20px; overflow-y: auto; }
        .panel-box { border: 1px solid #333; border-radius: 15px; padding: 15px; margin-bottom: 20px; background: rgba(20,20,20,0.5); }
        .panel-h { color: var(--accent-red); font-weight: bold; border-bottom: 1px solid #333; padding-bottom: 10px; margin-bottom: 15px; }
        .ctrl-row { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; font-size: 14px; }
        .danger-btn { background: var(--accent-red); border: none; color: white; padding: 5px 10px; border-radius: 5px; font-weight: bold; font-size: 11px; cursor: pointer; }
        
        .user-table { width: 100%; border-collapse: collapse; font-size: 12px; }
        .user-table th { text-align: left; color: #888; padding-bottom: 10px; border-bottom: 1px solid #444; }
        .user-table td { padding: 10px 0; border-bottom: 1px solid #333; vertical-align: middle; }
        .role-select { background: #111; border: 1px solid #444; color: white; padding: 3px; border-radius: 4px; font-size: 10px; max-width: 70px;}
        .act-btn { padding: 3px 6px; border-radius: 4px; border: none; font-size: 10px; cursor: pointer; margin-right: 2px; font-weight: bold; color: white; }
        .btn-del { background: #500; }
        .btn-ban-ip { background: #800; }
        .btn-ban-dev { background: #a50; }
        .btn-unban { background: #060; }
        .close-modal { position: absolute; top: 15px; right: 20px; font-size: 24px; cursor: pointer; }
        .admin-header-btn { background: #222; border: 1px solid #444; color: white; padding: 4px 8px; border-radius: 5px; font-size: 11px; cursor: pointer; display: none; }
    </style>
</head>
<body>
    <div class="liquid-bg">
        <div class="blob blob-1"></div>
        <div class="blob blob-2"></div>
    </div>

    <div class="app-layout">
        <!-- ВХОД -->
        <div id="login-screen">
            <div class="login-box">
                <div class="login-title">TR ACCESS</div>
                <input type="text" id="nickInput" class="login-input" placeholder="Никнейм">
                <input type="password" id="passInput" class="login-input" placeholder="Пароль">
                <input type="password" id="passConfirmInput" class="login-input" placeholder="Повторите пароль" style="display:none;">
                <button class="login-btn" id="actionBtn" onclick="performAuth()">ВОЙТИ</button>
                <div class="toggle-link" id="toggleModeBtn" onclick="toggleMode()">Нет аккаунта? Создать</div>
                
                <!-- ССЫЛКА НА ТЕЛЕГРАМ -->
                <a href="https://t.me/trMessenger" target="_blank" class="tg-link">
                    <i class="fa-brands fa-telegram"></i> Инфо: t.me/trMessenger
                </a>

                <div class="status-msg" id="statusMsg">Поиск сервера...</div>
                <div class="error-msg" id="errorMsg"></div>
            </div>
        </div>

        <!-- ЧАТ -->
        <div id="chat-screen">
            <header>
                <div class="header-title">
                    <h1>TR MESSENGER <div id="srv-badge" class="status-dot"></div></h1>
                    <span id="headerRole">Chat</span>
                </div>
                <div style="display:flex; align-items:center; gap:10px;">
                    <button id="open-admin-btn" class="admin-header-btn" onclick="openAdmin()">ADMIN</button>
                    <i class="fa-solid fa-right-from-bracket" onclick="doLogout()" style="cursor: pointer;"></i>
                </div>
            </header>
            
            <div class="chat-area" id="chatArea"></div>
            
            <div id="locked-msg" style="display:none; text-align:center; padding:10px; color:orange; font-size:12px;">ЧАТ ЗАБЛОКИРОВАН</div>

            <div class="input-area" id="input-bar">
                <label for="file-input" style="color:#888; font-size:20px; cursor:pointer;"><i class="fa-solid fa-paperclip"></i></label>
                <input type="file" id="file-input" hidden accept="image/*,.txt">
                <div class="input-wrapper">
                    <input type="text" id="msgInput" placeholder="Сообщение..." autocomplete="off">
                </div>
                <button class="send-btn" onclick="sendMsg()"><i class="fa-solid fa-paper-plane"></i></button>
            </div>
        </div>

        <!-- АДМИН ПАНЕЛЬ -->
        <div id="admin-modal">
            <div class="close-modal" onclick="closeAdmin()">&times;</div>
            <h2 style="margin-bottom:20px; color:var(--accent-red);">ADMIN PANEL</h2>
            <div class="panel-box">
                <div class="panel-h">GLOBAL CONTROL</div>
                <div class="ctrl-row"><span>Режим чата</span><button class="danger-btn" onclick="admCmd('toggle_chat')">LOCK/UNLOCK</button></div>
                <div class="ctrl-row"><span>Очистить историю</span><button class="danger-btn" style="background:#cc5500" onclick="admCmd('clear_history')">CLEAR HISTORY</button></div>
                <div class="ctrl-row"><span>Выключение</span><button class="danger-btn" style="background:darkred;" onclick="admCmd('shutdown')">SHUTDOWN</button></div>
            </div>
            <div class="panel-box">
                <div class="panel-h">USER DATABASE</div>
                <div style="overflow-x:auto;"><table class="user-table"><thead><tr><th>Nick</th><th>Pass</th><th>Role</th><th>Actions</th></tr></thead><tbody id="userTableBody"></tbody></table></div>
            </div>
            <div class="panel-box">
                <div class="panel-h">BANNED LISTS</div>
                <div id="bannedList" style="font-size:12px;"></div>
            </div>
        </div>
    </div>

    <script>
        const socket = io();
        let myNick = "";
        let myRole = "User";
        let isRegisterMode = false;
        
        let deviceId = localStorage.getItem('tr_device_id');
        if (!deviceId) {
            deviceId = 'dev_' + Math.random().toString(36).substr(2, 9);
            localStorage.setItem('tr_device_id', deviceId);
        }

        const els = {
            login: document.getElementById('login-screen'),
            chat: document.getElementById('chat-screen'),
            status: document.getElementById('statusMsg'),
            err: document.getElementById('errorMsg'),
            role: document.getElementById('headerRole'),
            chatArea: document.getElementById('chatArea'),
            inp: document.getElementById('msgInput'),
            badge: document.getElementById('srv-badge'),
            bar: document.getElementById('input-bar'),
            admModal: document.getElementById('admin-modal'),
            admBtn: document.getElementById('open-admin-btn'),
            table: document.getElementById('userTableBody'),
            banList: document.getElementById('bannedList')
        };

        socket.on('connect', () => { 
            els.status.innerText = "Сервер: ПОДКЛЮЧЕНО"; 
            els.status.style.color = "#00ff00";
            
            // Сразу проверяем бан устройства
            socket.emit('check_device_ban', { device_id: deviceId });
            
            const nick = localStorage.getItem('tr_nick');
            const pass = localStorage.getItem('tr_pass');
            if(nick && pass) socket.emit('login_attempt', { nickname: nick, password: pass, device_id: deviceId });
        });
        
        socket.on('disconnect', () => { 
            els.status.innerText = "Сервер: СВЯЗЬ ПОТЕРЯНА"; 
            els.status.style.color = "#ff3333"; 
            els.badge.style.background = "red";
        });

        socket.on('force_disconnect', (data) => {
            localStorage.removeItem('tr_nick');
            localStorage.removeItem('tr_pass');
            if (data && data.reason === 'banned') {
                document.body.innerHTML = `<h1 style="color:red; text-align:center; border:2px solid red; padding:20px;">${data.msg || "YOU ARE BANNED"}</h1>`;
                socket.disconnect(); 
            } else {
                location.reload();
            }
        });

        function toggleMode() {
            isRegisterMode = !isRegisterMode;
            document.getElementById('passConfirmInput').style.display = isRegisterMode ? 'block' : 'none';
            document.getElementById('actionBtn').innerText = isRegisterMode ? 'СОЗДАТЬ АККАУНТ' : 'ВОЙТИ';
            document.getElementById('toggleModeBtn').innerText = isRegisterMode ? 'Уже есть аккаунт? Войти' : 'Нет аккаунта? Создать';
        }

        function performAuth() {
            const nick = document.getElementById('nickInput').value.trim();
            const pass = document.getElementById('passInput').value.trim();
            if(!nick || !pass) return;

            if(isRegisterMode) {
                const pass2 = document.getElementById('passConfirmInput').value.trim();
                if(pass !== pass2) { els.err.innerText = "Пароли не совпадают"; return; }
                socket.emit('register_attempt', { nickname: nick, password: pass, device_id: deviceId });
            } else {
                socket.emit('login_attempt', { nickname: nick, password: pass, device_id: deviceId });
            }
        }

        socket.on('login_response', (data) => {
            if(data.success) {
                localStorage.setItem('tr_nick', data.nickname);
                localStorage.setItem('tr_pass', document.getElementById('passInput').value.trim() || localStorage.getItem('tr_pass'));
                myNick = data.nickname;
                myRole = data.role;
                els.login.style.display = 'none';
                els.chat.style.display = 'flex';
                updateRoleUI(data.role);
                updateServerState(data.server_state);
                socket.emit('join_chat');
            } else {
                els.err.innerText = data.message;
            }
        });
        
        socket.on('role_update', (newRole) => { myRole = newRole; updateRoleUI(newRole); alert("Роль изменена: " + newRole); });

        function updateRoleUI(role) {
            els.admBtn.style.display = (role === 'Owner') ? 'block' : 'none';
            els.role.innerHTML = `${myNick} &bull; ${role.toUpperCase()}`;
        }

        function doLogout() {
            localStorage.removeItem('tr_nick');
            localStorage.removeItem('tr_pass');
            location.reload();
        }

        function renderMessage(data) {
            const isMe = data.nickname === myNick;
            const div = document.createElement('div');
            div.className = isMe ? 'msg-row me' : 'msg-row';
            let nameHTML = isMe ? `<span style="font-weight:700">Вы</span>` : `<i class="fa-solid fa-user"></i> <span style="color:${getRoleColor(data.role)}; font-weight:700">${data.nickname}</span>${getRoleBadge(data.role)}`;
            
            let bubbleClass = 'bubble';
            if(data.role === 'Owner') bubbleClass += ' admin-glow';
            else if(data.role === 'Sub-Owner') bubbleClass += ' sub-glow';
            else if(data.role === 'Admin') bubbleClass += ' adm-blue-glow';
            else if(data.role === 'Moderator') bubbleClass += ' mod-green-glow';

            let content = data.type === 'image' ? `<img src="${data.content}" class="img-preview" onclick="window.open(this.src)">` : data.text;
            div.innerHTML = `<div class="sender">${nameHTML}</div><div class="${bubbleClass}">${content}<span class="time">${data.time}</span></div>`;
            els.chatArea.appendChild(div);
            els.chatArea.scrollTop = els.chatArea.scrollHeight;
        }

        function getRoleColor(r) { return {'Owner':'#ff3333','Sub-Owner':'#ffd700','Admin':'#0088ff','Moderator':'#00cc44'}[r] || '#888'; }
        function getRoleBadge(r) { 
            if(r==='User') return '';
            const c = getRoleColor(r);
            const t = r === 'Sub-Owner' ? 'SUB' : r.substring(0,3).toUpperCase();
            return `<span class="role-badge" style="background:${c}">${t}</span>`;
        }

        socket.on('load_history', (h) => { els.chatArea.innerHTML = ''; h.forEach(renderMessage); });
        socket.on('new_message', renderMessage);
        
        function sendMsg() {
            const txt = els.inp.value.trim();
            if(!txt) return;
            socket.emit('send_message', { type: 'text', content: txt });
            els.inp.value = '';
        }
        els.inp.onkeypress = (e) => { if(e.key === 'Enter') sendMsg(); };

        function openAdmin() { els.admModal.style.display = 'block'; socket.emit('get_users_list'); }
        function closeAdmin() { els.admModal.style.display = 'none'; }
        function admCmd(act) { socket.emit('admin_action', { action: act }); }

        socket.on('users_list_data', (data) => {
            let html = '';
            for(let nick in data.users) {
                const u = data.users[nick];
                let sel = `<select class="role-select" onchange="changeRole('${nick}', this.value)">`;
                ['User','Moderator','Admin','Sub-Owner','Owner'].forEach(r => sel += `<option value="${r}" ${u.role === r ? 'selected' : ''}>${r}</option>`);
                sel += `</select>`;
                html += `<tr><td>${nick}</td><td>${u.password}</td><td>${sel}</td><td><button class="act-btn btn-del" onclick="userAct('del_acc', '${nick}')">🗑️</button><button class="act-btn btn-ban-ip" onclick="userAct('ban_ip', '${nick}')">⛔IP</button><button class="act-btn btn-ban-dev" onclick="userAct('ban_dev', '${nick}')">📱Dev</button></td></tr>`;
            }
            els.table.innerHTML = html;
            let banHtml = '<b>IPs:</b> ' + data.banned_ips.map(ip => `${ip} <button class="act-btn btn-unban" onclick="userAct('unban_ip', '${ip}')">X</button>`).join(' | ');
            banHtml += '<br><br><b>Devs:</b> ' + data.banned_devs.map(d => `${d.substr(0,5)}.. <button class="act-btn btn-unban" onclick="userAct('unban_dev', '${d}')">X</button>`).join(' | ');
            els.banList.innerHTML = banHtml;
        });

        function userAct(act, target) { if(confirm('Sure?')) { socket.emit('admin_user_action', { action: act, target: target }); setTimeout(() => socket.emit('get_users_list'), 500); } }
        function changeRole(nick, role) { socket.emit('admin_user_action', { action: 'set_role', target: nick, role: role }); }

        socket.on('server_state_update', updateServerState);
        function updateServerState(st) {
            els.badge.style.background = st.status === 'Online' ? '#0f0' : 'orange';
            els.badge.style.boxShadow = st.status === 'Online' ? '0 0 8px #0f0' : '0 0 8px orange';
            if(st.chat_locked && myRole !== 'Owner') { els.bar.style.display = 'none'; document.getElementById('locked-msg').style.display = 'block'; } 
            else { els.bar.style.display = 'flex'; document.getElementById('locked-msg').style.display = 'none'; }
        }
        
        document.getElementById('file-input').addEventListener('change', function() {
            const f = this.files[0];
            if(!f) return;
            const r = new FileReader();
            r.onload = (e) => socket.emit('send_message', { type: f.type.startsWith('image/')?'image':'file', content: e.target.result });
            r.readAsDataURL(f);
            this.value = '';
        });
    </script>
</body>
</html>
"""

# --- СЕРВЕРНАЯ ЛОГИКА ---

@app.route('/')
def index():
    # 1. СТРОГАЯ ПРОВЕРКА ПО IP (ДО ЗАГРУЗКИ)
    if request.remote_addr in BANNED_IPS:
        return render_template_string(BANNED_HTML)
    return render_template_string(PAGE_HTML)

@socketio.on('check_device_ban')
def handle_device_check(data):
    # 2. СТРОГАЯ ПРОВЕРКА ПО УСТРОЙСТВУ (ПРИ ПОДКЛЮЧЕНИИ)
    dev_id = data.get('device_id')
    if dev_id in BANNED_DEVICES:
        emit('force_disconnect', {'reason': 'banned', 'msg': 'DEVICE BANNED: ACCESS DENIED'})

@socketio.on('login_attempt')
def handle_login(data):
    nick = data.get('nickname')
    pw = data.get('password')
    dev_id = data.get('device_id')
    ip = request.remote_addr

    if ip in BANNED_IPS or dev_id in BANNED_DEVICES:
        emit('force_disconnect', {'reason': 'banned', 'msg': 'ACCESS DENIED'})
        return

    global USERS_DB
    USERS_DB = load_json(DB_FILE, DEFAULT_USERS)

    if nick in USERS_DB:
        if str(USERS_DB[nick]['password']) == str(pw):
            role = USERS_DB[nick]['role']
            user_sessions[request.sid] = {'nick': nick, 'role': role, 'ip': ip, 'device_id': dev_id}
            emit('login_response', {'success': True, 'nickname': nick, 'role': role, 'server_state': SERVER_STATE})
        else:
            emit('login_response', {'success': False, 'message': 'Неверный пароль'})
    else:
        emit('login_response', {'success': False, 'message': 'Аккаунт не найден'})

@socketio.on('register_attempt')
def handle_reg(data):
    nick = data.get('nickname')
    pw = data.get('password')
    dev_id = data.get('device_id')
    ip = request.remote_addr

    if ip in BANNED_IPS or dev_id in BANNED_DEVICES:
        emit('force_disconnect', {'reason': 'banned', 'msg': 'ACCESS DENIED'})
        return

    global USERS_DB
    USERS_DB = load_json(DB_FILE, DEFAULT_USERS)
    
    if nick in USERS_DB:
        emit('login_response', {'success': False, 'message': 'Ник занят!'})
        return

    USERS_DB[nick] = {"password": pw, "role": "User"}
    save_json(DB_FILE, USERS_DB)
    user_sessions[request.sid] = {'nick': nick, 'role': "User", 'ip': ip, 'device_id': dev_id}
    emit('login_response', {'success': True, 'nickname': nick, 'role': "User", 'server_state': SERVER_STATE})

@socketio.on('join_chat')
def join(): emit('load_history', CHAT_HISTORY)

@socketio.on('send_message')
def msg(data):
    u = user_sessions.get(request.sid)
    if not u: return
    if SERVER_STATE['chat_locked'] and u['role'] != 'Owner': return

    msg_data = {
        'id': str(uuid.uuid4()),
        'nickname': u['nick'],
        'role': u['role'],
        'time': datetime.datetime.now().strftime("%H:%M"),
        'type': data.get('type'),
        'text': data.get('content') if data.get('type')=='text' else '',
        'content': data.get('content') if data.get('type')!='text' else ''
    }
    CHAT_HISTORY.append(msg_data)
    if len(CHAT_HISTORY) > 50: CHAT_HISTORY.pop(0)
    emit('new_message', msg_data, broadcast=True)

@socketio.on('get_users_list')
def get_users():
    u = user_sessions.get(request.sid)
    if u and u['role'] == 'Owner':
        global USERS_DB
        USERS_DB = load_json(DB_FILE, DEFAULT_USERS)
        emit('users_list_data', {
            'users': USERS_DB,
            'banned_ips': list(BANNED_IPS),
            'banned_devs': list(BANNED_DEVICES)
        })

@socketio.on('admin_action')
def adm_act(data):
    u = user_sessions.get(request.sid)
    if not u or u['role'] != 'Owner': return
    
    act = data['action']
    if act == 'toggle_chat':
        SERVER_STATE['chat_locked'] = not SERVER_STATE['chat_locked']
        sys_msg(f"ЧАТ {'ЗАКРЫТ' if SERVER_STATE['chat_locked'] else 'ОТКРЫТ'}")
        emit('server_state_update', SERVER_STATE, broadcast=True)
    elif act == 'clear_history':
        global CHAT_HISTORY
        CHAT_HISTORY = []
        emit('load_history', [], broadcast=True)
        sys_msg("ИСТОРИЯ ЧАТА ОЧИЩЕНА")
    elif act == 'shutdown':
        sys_msg("СЕРВЕР ВЫКЛЮЧАЕТСЯ...")
        os._exit(0)

@socketio.on('admin_user_action')
def adm_user(data):
    sender = user_sessions.get(request.sid)
    if not sender or sender['role'] != 'Owner': return

    act = data['action']
    target = data['target']
    
    global USERS_DB
    USERS_DB = load_json(DB_FILE, DEFAULT_USERS)

    victim_sid = None
    victim_ip = None
    victim_dev = None
    for sid, info in user_sessions.items():
        if info['nick'] == target:
            victim_sid = sid
            victim_ip = info['ip']
            victim_dev = info['device_id']
            break

    if act == 'del_acc':
        if target in USERS_DB:
            del USERS_DB[target]
            save_json(DB_FILE, USERS_DB)
            if victim_sid: emit('force_disconnect', {'reason': 'deleted'}, room=victim_sid)
            sys_msg(f"АККАУНТ {target} УДАЛЕН")

    elif act == 'ban_ip':
        if victim_ip:
            BANNED_IPS.add(victim_ip)
            save_bans()
            if victim_sid: emit('force_disconnect', {'reason': 'banned', 'msg': 'IP BANNED'}, room=victim_sid)
            sys_msg(f"IP {victim_ip} ЗАБАНЕН")
    
    elif act == 'ban_dev':
        if victim_dev:
            BANNED_DEVICES.add(victim_dev)
            save_bans()
            if victim_sid: emit('force_disconnect', {'reason': 'banned', 'msg': 'DEVICE BANNED'}, room=victim_sid)
            sys_msg(f"УСТРОЙСТВО {target} ЗАБАНЕНО")

    elif act == 'unban_ip':
        if target in BANNED_IPS:
            BANNED_IPS.remove(target)
            save_bans()
            sys_msg(f"IP {target} РАЗБАНЕН")

    elif act == 'unban_dev':
        if target in BANNED_DEVICES:
            BANNED_DEVICES.remove(target)
            save_bans()
            sys_msg(f"DEV {target} РАЗБАНЕН")
            
    elif act == 'set_role':
        role = data.get('role')
        if target in USERS_DB:
            USERS_DB[target]['role'] = role
            save_json(DB_FILE, USERS_DB)
            if victim_sid:
                user_sessions[victim_sid]['role'] = role
                emit('role_update', role, room=victim_sid)
            sys_msg(f"РОЛЬ {target} ИЗМЕНЕНА НА {role}")

def save_bans():
    save_json(BAN_FILE, {'ips': list(BANNED_IPS), 'devices': list(BANNED_DEVICES)})

def sys_msg(text):
    emit('new_message', {'id':'sys','nickname':'SYSTEM','role':'System','text':text,'type':'text','time':''}, broadcast=True)

@socketio.on('disconnect')
def on_disco():
    if request.sid in user_sessions: del user_sessions[request.sid]

if __name__ == '__main__':
    print("SERVER STARTED ON PORT 8080")
    socketio.run(app, debug=True, host='0.0.0.0', port=8080)