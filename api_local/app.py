from flask import Flask, request, jsonify
from flask_cors import CORS
from redis import Redis

app = Flask(__name__)
CORS(app)

# conexión a la base de datos Redis del docker-compose
r = Redis(host='db-kylo-fr', port=6379, decode_responses=True)

# PUNTO 1 y 2: agrega lugares a los grupos de interés
@app.route('/api/lugares', methods=['POST'])
def agregar():
    d = request.json
    # GEOADD: agrega el lugar al grupo especificado
    r.geoadd(d['grupo'], (d['lon'], d['lat'], d['nombre']))
    return jsonify({"status": "ok", "mensaje": "Lugar agregado exitosamente"}), 201

# PUNTO 3: Mostrar lugares en un radio de 5km (AHORA CON COORDENADAS)
@app.route('/api/lugares/cercanos', methods=['GET'])
def buscar():
    grupo = request.args.get('grupo')
    lat = float(request.args.get('lat'))
    lon = float(request.args.get('lon'))
    
    # Agregamos withcoord=True para que Redis nos dé la (longitud, latitud)
    res = r.geosearch(name=grupo, longitude=lon, latitude=lat, radius=5, unit='km', withdist=True, withcoord=True)
    
    lugares = []
    for x in res:
        # x es ahora así: [nombre, distancia, (longitud, latitud)]
        lugares.append({
            "nombre": x[0], 
            "distancia_km": x[1], 
            "grupo": grupo,
            "lon": x[2][0],  # Longitud
            "lat": x[2][1]   # Latitud
        })
    return jsonify(lugares)

# PUNTO 4: Distancia exacta (Con protección de errores)
@app.route('/api/distancia', methods=['POST'])
def calcular_distancia():
    data = request.json
    grupo = data.get('grupo')
    lugar = data.get('lugar')
    lat_user = data.get('lat_user')
    lon_user = data.get('lon_user')
    
    user_key = "usuario_temporal_req"
    r.geoadd(grupo, (lon_user, lat_user, user_key))
    dist = r.geodist(grupo, user_key, lugar, unit='km')
    r.zrem(grupo, user_key)
    
    # Nos aseguramos de devolver un número o un error claro
    if dist is None:
        return jsonify({"error": "No se pudo calcular la distancia en Redis"}), 400
        
    return jsonify({"distancia_km": dist})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)