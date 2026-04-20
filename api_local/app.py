from flask import Flask, request, jsonify
from flask_cors import CORS
from redis import Redis

app = Flask(__name__)

# habilitamos cors para que el frontend (en otro puerto/container) pueda hablarle a esta api
# sin cors el navegador bloquea los pedidos por seguridad
CORS(app)

# nos conectamos a redis usando el nombre del servicio definido en docker-compose
# decode_responses=True hace que redis nos devuelva strings normales en vez de bytes
r = Redis(host='redis-db', port=6379, decode_responses=True)


# punto 1 y 2: endpoint para agregar un lugar a un grupo
# recibe un POST con json: { grupo, nombre, lat, lon }
@app.route('/api/lugares', methods=['POST'])
def agregar():
    # agarramos el cuerpo del pedido que mandó el frontend como json
    d = request.json

    # GEOADD guarda el lugar en redis con sus coordenadas geográficas
    # el orden es siempre: (longitud, latitud, nombre) — redis usa lon primero
    r.geoadd(d['grupo'], (d['lon'], d['lat'], d['nombre']))

    # le avisamos al frontend que todo salió bien con un 201 (created)
    return jsonify({"status": "ok", "mensaje": "Lugar agregado exitosamente"}), 201


# punto 3: endpoint para buscar lugares cercanos al usuario
# recibe un GET con parámetros: grupo, lat, lon
# devuelve todos los lugares del grupo que estén a menos de 5km

@app.route('/api/lugares/cercanos', methods=['GET'])
def buscar():
    # tomamos los parámetros que mandó el frontend en la url
    grupo = request.args.get('grupo')

    # los convertimos a float porque la url los manda como texto
    lat = float(request.args.get('lat'))
    lon = float(request.args.get('lon'))

    # GEOSEARCH es el comando de redis que busca lugares dentro de un radio
    # le pasamos el grupo (que es la "clave" en redis), las coordenadas del usuario,
    # el radio de 5km, y le pedimos que nos devuelva también la distancia y las coordenadas
    # sort='ASC' ordena los resultados del más cercano al más lejano
    res = r.geosearch(
        name=grupo,
        longitude=lon,
        latitude=lat,
        radius=5,
        unit='km',
        withdist=True,
        withcoord=True,
        sort='ASC'
    )

    # armamos la lista de resultados para devolvérsela al frontend
    lugares = []
    for x in res:
        # redis devuelve cada resultado así: [nombre, distancia, (longitud, latitud)]
        # lo convertimos a un diccionario más cómodo de usar en el frontend
        lugares.append({
            "nombre": x[0],        # nombre del lugar tal como se guardó
            "distancia_km": x[1],  # distancia desde el usuario en kilómetros
            "grupo": grupo,        # repetimos el grupo para que el frontend lo tenga
            "lon": x[2][0],        # longitud del lugar guardada en redis
            "lat": x[2][1]         # latitud del lugar guardada en redis
        })

    # devolvemos la lista completa como json
    return jsonify(lugares)


# punto 4: endpoint para calcular la distancia exacta
# recibe un POST con json: { grupo, lugar, lat_user, lon_user }
# usa GEODIST de redis para calcular la distancia real entre dos puntos

@app.route('/api/distancia', methods=['POST'])
def calcular_distancia():
    # tomamos los datos que mandó el frontend
    data = request.json
    grupo = data.get('grupo')         # el grupo donde está el lugar
    lugar = data.get('lugar')         # el nombre del lugar destino
    lat_user = data.get('lat_user')   # latitud actual del usuario
    lon_user = data.get('lon_user')   # longitud actual del usuario

    # como GEODIST solo calcula distancia entre dos puntos que YA están en redis,
    # tenemos que agregar temporalmente la posición del usuario al mismo grupo
    user_key = "usuario_temporal_req"
    r.geoadd(grupo, (lon_user, lat_user, user_key))

    # ahora sí le pedimos a redis la distancia entre el usuario temporal y el lugar destino
    # unit='km' para que nos devuelva en kilómetros
    dist = r.geodist(grupo, user_key, lugar, unit='km')

    # borramos el punto temporal del usuario para no ensuciar los datos del grupo
    r.zrem(grupo, user_key)

    # si redis devolvió None, significa que el lugar no existe en ese grupo
    if dist is None:
        return jsonify({"error": "No se pudo calcular la distancia en Redis"}), 400

    # si todo salió bien, devolvemos la distancia en kilómetros
    return jsonify({"distancia_km": dist})


# punto de entrada cuando corremos el archivo directamente
# escucha en todas las interfaces (0.0.0.0) para que funcione dentro del container de docker
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)