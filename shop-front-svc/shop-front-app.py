# Corrected `shop-front-app.py`
from flask import Flask, render_template
import requests

app = Flask(__name__)

@app.route('/get-catalog')
def get_catalog():
    try:
        response = requests.get('http://catalog-svc:5000/get-catalog', timeout=5)
        catalog_data = response.json()["catalog"]
        return render_template('shop-front.html.j2', catalog=catalog_data.values())
    except Exception as e:
        return f"Error retrieving catalog: {str(e)}"

if __name__ == '__main__':
    app.run(debug=True, host="0.0.0.0", port=5000)
