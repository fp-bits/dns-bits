# dns-bits: DNS Playground con Gandi LiveDNS

Clon educativo de [Mess With DNS](https://jvns.ca/blog/2021/12/15/mess-with-dns/) de Julia Evans: generas una zona aleatoria, creas registros desde el navegador y los consultas con `dig`. A diferencia del original, no muestra las consultas recibidas (LiveDNS es quien responde).

```
index.html ──fetch──> dnsplay.py ──HTTPS──> Gandi LiveDNS <──dig── alumno
```

## Aviso de seguridad

El token de Gandi puede modificar **toda** la zona. Usa un dominio dedicado al laboratorio. La API no tiene autenticación: publícala solo en la red del aula o detrás de `auth_basic`.

## Requisitos

- Dominio con LiveDNS en Gandi
- [Personal Access Token](https://api.gandi.net/docs/authentication/) con permiso sobre ese dominio
- Debian: `sudo apt install python3-flask python3-requests dnsutils`

## Probar en local

```bash
git clone https://github.com/fp-bits/dns-bits.git
cd dns-bits
cp env.example .env      # edita token y dominio
set -a; . ./.env; set +a
python3 dnsplay.py       # http://localhost:5000
```

## Desplegar (systemd + nginx)

```bash
sudo git clone https://github.com/fp-bits/dns-bits.git /var/www/dns-bits
cd /var/www/dns-bits
sudo install -m 600 env.example /etc/dnsplay.env   # edítalo
sudo cp dnsplay.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now dnsplay
sudo cp nginx.conf /etc/nginx/sites-available/dnsplay   # ajusta server_name
sudo ln -s /etc/nginx/sites-available/dnsplay /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

## Ficheros

| Fichero | Función |
|:--|:--|
| `dnsplay.py` | API Flask y servidor del frontend |
| `index.html` | Interfaz en HTML, CSS y JavaScript sin frameworks |
| `env.example` | Variables de configuración |
| `dnsplay.service` | Unidad systemd |
| `nginx.conf` | Proxy inverso con límite de peticiones |

## Para el aula

1. Crea un registro `A` y consúltalo con `dig`. ¿Qué significa el TTL?
2. Consulta un nombre antes de crearlo. ¿Qué es la caché negativa?
3. Compara `dig @<nameserver-autoritativo>` con `dig @9.9.9.9`.
4. Crea un `CNAME` y sigue la cadena de resolución.

## Referencias

- [MDN: ¿Qué es un nombre de dominio?](https://developer.mozilla.org/en-US/docs/Learn_web_development/Howto/Web_mechanics/What_is_a_domain_name)
- [API de Gandi LiveDNS](https://api.gandi.net/docs/livedns/)

## Licencia

GPL v2, ver [LICENSE](LICENSE).
