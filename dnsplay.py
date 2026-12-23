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
DOMAIN_BASE = os.getenv('DOMAIN_BASE', 'dnsplay.edu')  # Tu dominio en Gandi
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
            "nameservers": [...],  # los de tu zona
            "ttl_default": 300
        }
    """
    subdomain = random_subdomain()
    full_domain = f"{subdomain}.{DOMAIN_BASE}"
    
    ns = gandi_request('GET', '/nameservers')
    if 'error' in ns:
        return jsonify(ns), 502

    return jsonify({
        'subdomain': subdomain,
        'full_domain': full_domain,
        'nameservers': ns,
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
        'message': f'✅ Prueba con: dig {record_name}.{DOMAIN_BASE} {record_type}'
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
    print("=" * 60)
    
    app.run(host='127.0.0.1', port=5000)
