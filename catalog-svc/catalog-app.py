from flask import Flask, request, jsonify
import redis
import json

app = Flask(__name__)

# connect to redis
r = redis.Redis(host='catalog-db', port=6379, decode_responses=True)

# route get-catalog, returns json
@app.route('/get-catalog')
def get_catalog():
    """
    Return the catalog as json
    """
    # get all keys and values from redis
    data = r.hgetall("catalog")

    # convert stored string back to json
    for key in data.keys():
        data[key] = json.loads(data[key])

    data = {"catalog": data}
    return jsonify(data)

# route to add new product to catalog
@app.route('/add-product', methods=['POST'])
def add_product():
    """
    Add the new product to the catalog
    """
    product = {
        "make": request.json['make'],
        "model": request.json['model'],
        "price": request.json['price']
    }

    # create a 'natural' key for make and product
    key = request.json['make'] + ':' + request.json['model']

    # store key and value in redis. Convert json to string first
    r.hset("catalog", key, json.dumps(product))

    return {"status": "ok"}

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
    