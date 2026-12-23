# DNS Playground con Gandi LiveDNS API

> Clon educativo de [Mess With DNS](https://jvns.ca/blog/2021/12/15/mess-with-dns/) por Julia Evans (@b0rk)

Sistema minimalista para experimentar con DNS en tiempo real, siguiendo la filosofía KISS y Unix.

---

## Índice

- [Idea Principal](#idea-principal)
- [Arquitectura](#arquitectura)
- [Requisitos](#requisitos)
- [Implementación](#implementación)
  - [Backend: dnsplay.py](#backend-dnsplaypy)
  - [Frontend: index.html](#frontend-indexhtml)
- [Despliegue](#despliegue)
- [Comparación vs PowerDNS](#comparación-vs-powerdns)
- [Troubleshooting](#troubleshooting)

---

## Aviso de seguridad

El token de Gandi puede modificar **toda** la zona. Usa un dominio dedicado al laboratorio, con un token limitado a él, y no expongas la API sin límite de peticiones.

---

## Idea Principal

**Concepto de Mess With DNS:**

> Generar subdominios únicos bajo tu dominio, permitir crear registros DNS via web, y ver el resultado en tiempo real con `dig`.

**Ventajas de usar Gandi API:**

- ❌ No DB propia
- ❌ No servidor DNS propio  
- ❌ No mantenimiento de infraestructura
- ✅ Gandi maneja todo el DNS
- ✅ Solo 1 script Python + 1 HTML
- ✅ Propagación global automática

---

## Arquitectura

```
┌─────────────────────────────────────────────────────────┐
│  Usuario crea registro A para abc123.dnsplay.edu       │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼ HTTP POST /api/records
┌─────────────────────────────────────────────────────────┐
│  Backend Flask (dnsplay.py)                             │
│  - Valida datos                                         │
│  - PUT a Gandi LiveDNS API                              │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼ PUT /domains/{domain}/records/{name}/{type}
┌─────────────────────────────────────────────────────────┐
│  Gandi LiveDNS API                                      │
│  - Actualiza zona DNS                                   │
│  - Propaga a nameservers (ns1/ns2/ns3.gandi.net)       │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼ dig @ns1.gandi.net abc123.dnsplay.edu
┌─────────────────────────────────────────────────────────┐
│  Usuario verifica con dig                               │
│  Respuesta: abc123.dnsplay.edu → 1.2.3.4               │
└─────────────────────────────────────────────────────────┘
```

**Flujo simplificado:**

1. Usuario genera subdominio aleatorio (ej: `abc123`)
2. Usuario añade registro: `@ A 1.2.3.4`
3. Backend → Gandi API → Zona DNS actualizada
4. Usuario prueba: `dig @ns1.gandi.net abc123.dnsplay.edu`

---

## Requisitos

### Dominio en Gandi

- Registro en [Gandi.net](https://www.gandi.net)
- Dominio activo (ej: `dnsplay.edu`)
- Nameservers apuntando a Gandi (por defecto ya están)

### API Key de Gandi

1. Login en [Gandi.net](https://admin.gandi.net)
2. Crear un **Personal Access Token** (las API keys antiguas están obsoletas)
3. Scope: `Manage domain name technical configurations`
4. Copiar la API key (formato: `abcd1234efgh5678...`)

### Software

```bash
# Debian/Ubuntu
sudo apt update
sudo apt install -y python3 python3-pip

# Dependencias Python
pip3 install flask flask-cors requests
```

---

## Implementación

### Backend: `dnsplay.py`

```python
#!/usr/bin/env python3
"""
DNS Playground - Backend minimalista usando Gandi LiveDNS API
Filosofía KISS: 1 archivo, sin DB, sin servidor DNS propio

Basado en: https://jvns.ca/blog/2021/12/15/mess-with-dns/
Documentación Gandi API: https://api.gandi.net/docs/livedns/
"""

import os
import random
import re
import string
import requests
from flask import Flask, request, jsonify, send_from_directory

# static_folder=None: no publicar el código fuente; sin CORS (mismo origen)
app = Flask(__name__, static_folder=None)

# ========== CONFIGURACIÓN ==========
GANDI_API_KEY = os.getenv('GANDI_API_KEY', 'TU_API_KEY_AQUI')
DOMAIN_BASE = 'dnsplay.edu'  # Cambia a tu dominio en Gandi
API_ENDPOINT = 'https://api.gandi.net/v5/livedns'

HEADERS = {
    'Authorization': f'Bearer {GANDI_API_KEY}',  # Personal Access Token
    'Content-Type': 'application/json'
}

VALID_TYPES = ['A', 'AAAA', 'CNAME', 'TXT', 'MX', 'NS', 'SRV']
TTL_DEFAULT = 300  # 5 minutos

# ========== HELPERS ==========

ZONE_RE = re.compile(r'[a-z0-9]{8}')
NAME_RE = re.compile(r'@|[a-z0-9_-]{1,63}(\.[a-z0-9_-]{1,63}){0,3}')

def valid(subdomain, name='@'):
    # Sin esto, un cliente podría pisar www, @ o el MX del dominio real
    return bool(ZONE_RE.fullmatch(subdomain) and NAME_RE.fullmatch(name))

def random_subdomain(length=8):
    """Genera subdominio aleatorio: abc12def"""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=length))

def gandi_request(method, path, json_data=None):
    """
    Wrapper para requests a Gandi API
    
    Args:
        method: GET, POST, PUT, DELETE
        path: /records/{name}/{type}
        json_data: payload JSON
    
    Returns:
        dict con respuesta o {'error': mensaje}
    """
    url = f"{API_ENDPOINT}/domains/{DOMAIN_BASE}{path}"
    
    try:
        if method == 'GET':
            r = requests.get(url, headers=HEADERS, timeout=10)
        elif method == 'POST':
            r = requests.post(url, headers=HEADERS, json=json_data, timeout=10)
        elif method == 'PUT':
            r = requests.put(url, headers=HEADERS, json=json_data, timeout=10)
        elif method == 'DELETE':
            r = requests.delete(url, headers=HEADERS, timeout=10)
        
        r.raise_for_status()
        return r.json() if r.text else {'message': 'OK'}
    
    except requests.exceptions.HTTPError as e:
        print(f"❌ Gandi API error: {e.response.text}")
        return {'error': e.response.text}
    except Exception as e:
        print(f"❌ Request error: {str(e)}")
        return {'error': str(e)}

# ========== ENDPOINTS ==========

@app.route('/')
def index():
    """Sirve el frontend HTML"""
    return send_from_directory('.', 'index.html')

@app.route('/api/subdomain', methods=['POST'])
def create_subdomain():
    """
    Genera un subdominio aleatorio para experimentos
    
    Returns:
        {
            "subdomain": "abc12def",
            "full_domain": "abc12def.dnsplay.edu",
            "nameservers": ["ns1.gandi.net", "ns2.gandi.net", "ns3.gandi.net"],
            "ttl_default": 300
        }
    """
    subdomain = random_subdomain()
    full_domain = f"{subdomain}.{DOMAIN_BASE}"
    
    return jsonify({
        'subdomain': subdomain,
        'full_domain': full_domain,
        'nameservers': ['ns1.gandi.net', 'ns2.gandi.net', 'ns3.gandi.net'],
        'ttl_default': TTL_DEFAULT
    })

@app.route('/api/records', methods=['POST'])
def add_record():
    """
    Añade/actualiza un registro DNS via Gandi API
    
    Body JSON:
        {
            "subdomain": "abc12def",
            "name": "@",           # @ para raíz, o "www", "api", etc
            "type": "A",
            "values": ["1.2.3.4"], # Array de valores
            "ttl": 300
        }
    
    Gandi API endpoint:
        PUT /domains/{domain}/records/{name}/{type}
    """
    data = request.get_json()
    
    subdomain = data.get('subdomain', '').strip()
    name = data.get('name', '@').strip()
    record_type = data.get('type', 'A').upper()
    values = data.get('values', [])
    ttl = int(data.get('ttl', TTL_DEFAULT))
    
    # Validaciones
    if not valid(subdomain, name):
        return jsonify({'error': 'zona o nombre no válidos'}), 400

    if not subdomain or not values:
        return jsonify({'error': 'subdomain y values requeridos'}), 400
    
    if record_type not in VALID_TYPES:
        return jsonify({'error': f'Tipo inválido. Válidos: {VALID_TYPES}'}), 400
    
    # Construir nombre completo del registro
    if name == '@':
        record_name = subdomain
    else:
        record_name = f"{name}.{subdomain}"
    
    # PUT a Gandi API
    # Gandi sobrescribe registros existentes del mismo name+type
    payload = {
        'rrset_values': values,
        'rrset_ttl': ttl
    }
    
    result = gandi_request('PUT', f'/records/{record_name}/{record_type}', payload)
    
    if 'error' in result:
        return jsonify(result), 500
    
    return jsonify({
        'name': f"{record_name}.{DOMAIN_BASE}",
        'type': record_type,
        'values': values,
        'ttl': ttl,
        'message': f'✅ Prueba con: dig @ns1.gandi.net {record_name}.{DOMAIN_BASE} {record_type}'
    }), 201

@app.route('/api/records/<subdomain>', methods=['GET'])
def list_records(subdomain):
    """
    Lista todos los registros DNS de un subdominio
    
    Nota: Gandi API no tiene filtrado directo por prefijo,
    hay que listar todos los registros y filtrar en el backend.
    """
    if not valid(subdomain):
        return jsonify([]), 400

    # Listar todos los registros del dominio
    result = gandi_request('GET', '/records')
    
    if 'error' in result:
        return jsonify([]), 500
    
    # Filtrar solo los del subdomain solicitado
    filtered = [
        r for r in result 
        if r['rrset_name'].endswith(f".{subdomain}") or r['rrset_name'] == subdomain
    ]
    
    # Reformatear para el frontend
    records = []
    for r in filtered:
        records.append({
            'name': f"{r['rrset_name']}.{DOMAIN_BASE}",
            'type': r['rrset_type'],
            'values': r['rrset_values'],
            'ttl': r['rrset_ttl']
        })
    
    return jsonify(records)

@app.route('/api/records/<subdomain>/<name>/<record_type>', methods=['DELETE'])
def delete_record(subdomain, name, record_type):
    """
    Elimina un registro DNS específico
    
    Args:
        subdomain: abc12def
        name: @ o www, api, etc
        record_type: A, AAAA, CNAME, etc
    
    Gandi API endpoint:
        DELETE /domains/{domain}/records/{name}/{type}
    """
    if not valid(subdomain, name) or record_type.upper() not in VALID_TYPES:
        return jsonify({'error': 'petición no válida'}), 400

    # Construir nombre completo
    if name == '@':
        record_name = subdomain
    else:
        record_name = f"{name}.{subdomain}"
    
    result = gandi_request('DELETE', f'/records/{record_name}/{record_type.upper()}')
    
    if 'error' in result:
        return jsonify(result), 500
    
    return jsonify({'message': 'Registro eliminado'}), 200

# ========== MAIN ==========

if __name__ == '__main__':
    # Verificar que la API key está configurada
    if GANDI_API_KEY == 'TU_API_KEY_AQUI':
        print("⚠️  ERROR: Configura GANDI_API_KEY")
        print("$ export GANDI_API_KEY='tu-api-key-de-gandi'")
        print("O edita GANDI_API_KEY en dnsplay.py")
        exit(1)
    
    print("=" * 60)
    print("🌐 DNS Playground - Backend activo")
    print("=" * 60)
    print(f"🔗 URL: http://localhost:5000")
    print(f"📡 Dominio base: {DOMAIN_BASE}")
    print(f"📝 Nameservers: ns1.gandi.net, ns2.gandi.net, ns3.gandi.net")
    print("=" * 60)
    
    app.run(host='127.0.0.1', port=5000)
```

---

### Frontend: `index.html`

```html
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>DNS Playground - Aprende DNS Hackeando</title>
    <style>
        /* ========== RESET & BASE ========== */
        * { 
            margin: 0; 
            padding: 0; 
            box-sizing: border-box; 
        }
        
        body {
            font-family: 'Courier New', monospace;
            background: #0d1117;
            color: #c9d1d9;
            padding: 2rem;
            line-height: 1.6;
        }
        
        .container { 
            max-width: 900px; 
            margin: 0 auto; 
        }
        
        /* ========== TYPOGRAPHY ========== */
        h1 { 
            color: #58a6ff; 
            margin-bottom: 0.5rem;
            font-size: 2rem;
        }
        
        .subtitle {
            color: #8b949e;
            margin-bottom: 2rem;
            border-left: 3px solid #58a6ff;
            padding-left: 1rem;
        }
        
        /* ========== BOXES ========== */
        .box {
            background: #161b22;
            border: 1px solid #30363d;
            border-radius: 6px;
            padding: 1.5rem;
            margin-bottom: 1.5rem;
        }
        
        .box h2 {
            color: #58a6ff;
            margin-bottom: 1rem;
            font-size: 1.3rem;
        }
        
        /* ========== BUTTONS ========== */
        button {
            background: #238636;
            color: white;
            border: none;
            padding: 0.6rem 1.2rem;
            border-radius: 6px;
            cursor: pointer;
            font-family: inherit;
            font-weight: bold;
            transition: background 0.2s;
        }
        
        button:hover { 
            background: #2ea043; 
        }
        
        .btn-danger {
            background: #da3633;
        }
        
        .btn-danger:hover { 
            background: #f85149; 
        }
        
        /* ========== INPUTS ========== */
        input, select {
            background: #0d1117;
            border: 1px solid #30363d;
            color: #c9d1d9;
            padding: 0.6rem;
            border-radius: 6px;
            font-family: inherit;
            width: 100%;
            margin-bottom: 0.5rem;
        }
        
        input:focus, select:focus {
            outline: none;
            border-color: #58a6ff;
        }
        
        /* ========== LAYOUT ========== */
        .grid {
            display: grid;
            grid-template-columns: 1fr 1fr 2fr auto;
            gap: 0.5rem;
            align-items: end;
        }
        
        /* ========== ZONE DISPLAY ========== */
        .zone-display {
            background: #0d1117;
            padding: 1rem;
            border: 2px solid #238636;
            border-radius: 6px;
            margin: 1rem 0;
        }
        
        .zone-display code {
            color: #7ee787;
            font-size: 1.2rem;
            font-weight: bold;
        }
        
        /* ========== RECORDS ========== */
        .record {
            background: #0d1117;
            padding: 0.8rem;
            border-radius: 6px;
            margin-bottom: 0.5rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-left: 3px solid #58a6ff;
        }
        
        .type-badge {
            display: inline-block;
            background: #58a6ff;
            color: #0d1117;
            padding: 0.2rem 0.6rem;
            border-radius: 3px;
            font-size: 0.8rem;
            font-weight: bold;
            margin-right: 0.5rem;
        }
        
        /* ========== CODE BLOCKS ========== */
        pre {
            background: #0d1117;
            padding: 1rem;
            border-radius: 6px;
            overflow-x: auto;
            border: 1px solid #30363d;
        }
        
        code { 
            color: #79c0ff; 
        }
        
        /* ========== UTILS ========== */
        .info { 
            color: #8b949e; 
            font-size: 0.9rem; 
            margin-top: 0.5rem;
        }
        
        .empty {
            color: #8b949e;
            font-style: italic;
            text-align: center;
            padding: 2rem;
        }
    </style>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <h1>🔧 DNS Playground</h1>
        <p class="subtitle">
            Hackea DNS sin romper nada. Crea registros, experimenta, aprende.
        </p>
        
        <!-- ① Generar zona -->
        <div class="box">
            <h2>① Genera tu zona DNS experimental</h2>
            <button onclick="generateZone()">🎲 Generar Subdominio Aleatorio</button>
            
            <div id="zone-info" style="display:none;">
                <div class="zone-display">
                    Tu zona DNS: <code id="zone-name"></code>
                </div>
                <p class="info">
                    🌍 Nameservers: ns1.gandi.net, ns2.gandi.net, ns3.gandi.net
                </p>
            </div>
        </div>
        
        <!-- ② Añadir registros -->
        <div class="box">
            <h2>② Añade registros DNS</h2>
            <div class="grid">
                <input type="text" id="name" placeholder="Nombre (@=raíz)" value="@">
                <select id="type">
                    <option>A</option>
                    <option>AAAA</option>
                    <option>CNAME</option>
                    <option>TXT</option>
                    <option>MX</option>
                </select>
                <input type="text" id="value" placeholder="Valor (ej: 1.2.3.4)">
                <button onclick="addRecord()">➕</button>
            </div>
            <p class="info">
                TTL fijo: 300 segundos (5 min). Soporta múltiples valores separados por comas.
            </p>
        </div>
        
        <!-- ③ Lista de registros -->
        <div class="box">
            <h2>③ Tus registros actuales</h2>
            <div id="records">
                <div class="empty">Genera una zona primero...</div>
            </div>
        </div>
        
        <!-- ④ Test DNS -->
        <div class="box">
            <h2>④ Prueba tu DNS</h2>
            <pre><code id="dig-cmd">dig @ns1.gandi.net tu-zona.dnsplay.edu</code></pre>
            <p class="info">
                ⏱️ Puede tardar 1-2 minutos en propagarse a todos los nameservers de Gandi.
            </p>
        </div>
    </div>

    <script>
        // ========== CONFIGURACIÓN ==========
        const API = '/api';
        let zone = null;

        // Escapar datos antes de usar innerHTML (evita XSS)
        const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);

        // ========== FUNCIONES PRINCIPALES ==========

        async function generateZone() {
            const res = await fetch(`${API}/subdomain`, { method: 'POST' });
            const data = await res.json();
            
            zone = data.subdomain;
            document.getElementById('zone-name').textContent = data.full_domain;
            document.getElementById('zone-info').style.display = 'block';
            document.getElementById('dig-cmd').textContent = 
                `dig @ns1.gandi.net ${data.full_domain}`;
            
            loadRecords();
        }

        async function addRecord() {
            if (!zone) {
                alert('⚠️ Genera una zona primero');
                return;
            }
            
            const name = document.getElementById('name').value.trim();
            const type = document.getElementById('type').value;
            const value = document.getElementById('value').value.trim();
            
            if (!value) {
                alert('⚠️ El valor es obligatorio');
                return;
            }
            
            // Soportar múltiples valores separados por comas
            const values = value.split(',').map(v => v.trim());
            
            const res = await fetch(`${API}/records`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    subdomain: zone,
                    name,
                    type,
                    values,
                    ttl: 300
                })
            });
            
            const data = await res.json();
            
            if (data.error) {
                alert(`❌ Error: ${data.error}`);
                return;
            }
            
            console.log('✅ Record created:', data);
            document.getElementById('value').value = '';
            
            loadRecords();
        }

        async function loadRecords() {
            if (!zone) return;
            
            const res = await fetch(`${API}/records/${zone}`);
            const records = await res.json();
            
            const container = document.getElementById('records');
            
            if (records.length === 0) {
                container.innerHTML = '<div class="empty">Sin registros. Añade uno arriba ☝️</div>';
                return;
            }
            
            container.innerHTML = records.map(r => `
                <div class="record">
                    <div>
                        <span class="type-badge">${r.type}</span>
                        <strong>${esc(r.name)}</strong> → ${esc(r.values.join(', '))}
                        <span style="color: #8b949e; font-size: 0.85rem;">(TTL: ${r.ttl}s)</span>
                    </div>
                    <button class="btn-danger" onclick="deleteRecord('${esc(r.name)}', '${esc(r.type)}')">
                        🗑️
                    </button>
                </div>
            `).join('');
        }

        async function deleteRecord(fullName, type) {
            // Extraer subdomain y name de fullName
            // Ejemplo: "www.abc123.dnsplay.edu" → subdomain="abc123", name="www"
            const parts = fullName.replace('.dnsplay.edu', '').split('.');
            const name = parts.length > 1 ? parts.slice(0, -1).join('.') : '@';
            
            const res = await fetch(`${API}/records/${zone}/${name}/${type}`, {
                method: 'DELETE'
            });
            
            if (res.ok) {
                console.log('✅ Record deleted');
            }
            
            loadRecords();
        }

        // ========== AUTO-REFRESH ==========
        // Refrescar lista de registros cada 10 segundos
        setInterval(() => {
            if (zone) loadRecords();
        }, 10000);
    </script>
</body>
</html>
```

---

## Despliegue

### Opción 1: Local (desarrollo)

```bash
# Clonar o crear directorio
mkdir dns-playground
cd dns-playground

# Crear archivos (copiar contenido de arriba)
nano dnsplay.py
nano index.html

# Configurar API key
export GANDI_API_KEY='tu-api-key-de-gandi'

# Editar dominio en dnsplay.py
# DOMAIN_BASE = 'tudominio.edu'

# Instalar dependencias
pip3 install flask flask-cors requests

# Ejecutar
python3 dnsplay.py
```

Acceder a: http://localhost:5000

---

### Opción 2: Servidor con systemd

```bash
# En tu servidor (ej: maps.librebits.info)
cd /var/www
sudo mkdir dns-playground
cd dns-playground

# Crear archivos
sudo nano dnsplay.py    # Copiar código
sudo nano index.html    # Copiar código

# Permisos
sudo chown -R www-data:www-data /var/www/dns-playground
sudo chmod +x dnsplay.py

# Instalar dependencias
sudo pip3 install flask flask-cors requests
```

**Crear servicio systemd:**

```bash
sudo tee /etc/systemd/system/dnsplay.service << 'EOF'
[Unit]
Description=DNS Playground con Gandi API
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/var/www/dns-playground
Environment="GANDI_API_KEY=tu-api-key-de-gandi"
ExecStart=/usr/bin/python3 /var/www/dns-playground/dnsplay.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

# Activar servicio
sudo systemctl daemon-reload
sudo systemctl enable --now dnsplay.service

# Verificar
sudo systemctl status dnsplay.service
sudo journalctl -u dnsplay.service -f
```

---

### Opción 3: Nginx reverse proxy

```nginx
# /etc/nginx/sites-available/dnsplay
server {
    listen 80;
    server_name dnsplay.tudominio.edu;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    # Logs
    access_log /var/log/nginx/dnsplay-access.log;
    error_log /var/log/nginx/dnsplay-error.log;
}
```

```bash
# Activar
sudo ln -sf /etc/nginx/sites-available/dnsplay /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

**Con HTTPS (Certbot):**

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d dnsplay.tudominio.edu
```

---

## Comparación vs PowerDNS

| Aspecto | PowerDNS (self-hosted) | Gandi API |
|:--------|:-----------------------|:----------|
| **Servidor DNS** | PowerDNS (tú lo instalas y mantienes) | Gandi nameservers ✅ |
| **Base de datos** | MySQL/PostgreSQL (tú) | Gandi backend ✅ |
| **Código backend** | ~200 líneas Python | ~150 líneas Python |
| **Mantenimiento** | Alto (updates, backups, monitoring) | Cero |
| **Latencia DNS** | <1ms (local) | ~20-50ms (global CDN) |
| **Escalabilidad** | Manual (más servidores) | Automática (Gandi CDN) |
| **Propagación DNS** | Inmediata en tu server | 1-2 min a todos los NS |
| **Anycast DNS** | No (a menos que configures) | Sí (Gandi tiene anycast) |
| **Costo** | Servidor + mantenimiento | Solo dominio + API gratis |
| **Complejidad** | Alta | Baja (KISS) |
| **Logs de queries** | Requiere dnstap/Lua hooks | No disponible via API |
| **Ideal para** | Aprender DNS a bajo nivel | Prototipos rápidos, enseñanza |

**Resultado:** Para un playground educativo, Gandi API es la opción KISS ✅

---

## Troubleshooting

### Error: "API key inválida"

```bash
# Verificar variable de entorno
echo $GANDI_API_KEY

# O verificar en dnsplay.py
grep GANDI_API_KEY dnsplay.py

# Regenerar API key en Gandi
# Login → Security → Generate new API Key
```

---

### Error: "Domain not found"

```bash
# Verificar que el dominio está en Gandi
curl -H "Authorization: Bearer $GANDI_API_KEY" \
     https://api.gandi.net/v5/livedns/domains

# Debe aparecer tu dominio en la lista
```

---

### Los registros no se propagan

```bash
# Verificar que la API respondió OK
curl -X PUT \
  -H "Authorization: Bearer $GANDI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"rrset_values":["1.2.3.4"],"rrset_ttl":300}' \
  https://api.gandi.net/v5/livedns/domains/tudominio.edu/records/test/A

# Verificar con dig (esperar 1-2 minutos)
dig @ns1.gandi.net test.tudominio.edu A
dig @ns2.gandi.net test.tudominio.edu A
dig @ns3.gandi.net test.tudominio.edu A
```

---

### El servicio no arranca

```bash
# Ver logs completos
sudo journalctl -u dnsplay.service -n 50 --no-pager

# Verificar puerto 5000 disponible
sudo netstat -tulpn | grep 5000

# Probar manualmente
cd /var/www/dns-playground
export GANDI_API_KEY='tu-key'
python3 dnsplay.py
```

---

## Mejoras futuras

1. **Rate limiting** por IP (evitar abuso)
2. **Limpieza automática** de registros antiguos (cronjob)
3. **WebSocket** para updates en tiempo real
4. **Query logging** usando servicio externo (Gandi no lo expone via API)
5. **Soporte DNSSEC** (Gandi lo soporta, pero requiere configuración adicional)
6. **Multi-dominio** (permitir que usuarios usen diferentes dominios base)
7. **Auth simple** con tokens para proteger la API

---

## Referencias

- [Mess With DNS - Julia Evans](https://jvns.ca/blog/2021/12/15/mess-with-dns/)
- [Mess With DNS en vivo](https://messwithdns.net)
- [Gandi LiveDNS API Docs](https://api.gandi.net/docs/livedns/)
- [Flask Quickstart](https://flask.palletsprojects.com/en/stable/quickstart/)
- [MDN: DNS Concepts](https://developer.mozilla.org/en-US/docs/Learn/Common_questions/Web_mechanics/What_is_a_domain_name)

---

**Creado:** 2026-02-13  
**Filosofía:** KISS + Unix + FLOSS  
**Licencia:** GPL v2 (ver [LICENSE](LICENSE))  
**Autor:** fenix @ librebits.info
