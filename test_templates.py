from flask import Flask, render_template

app = Flask(__name__)

@app.route('/')
def test():
    try:
        return render_template('login.html')
    except Exception as e:
        return f"Error: {e}"

if __name__ == "__main__":
    app.run(debug=True)


