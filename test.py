from flask import Flask, Response, jsonify, render_template, request
from websockets.sync.client import connect
import atexit
import cv2
import RPi.GPIO as GPIO
import time
import queue
import threading

SERVO_PIN = 12
CAMERA_DEVICE = "/dev/video0"

GPIO.setmode(GPIO.BOARD)
GPIO.setup(SERVO_PIN, GPIO.OUT)
pwm = GPIO.PWM(SERVO_PIN, 50)
pwm.start(2.5)
time.sleep(1)
pwm.ChangeDutyCycle(0)
camera = cv2.VideoCapture(CAMERA_DEVICE)

camera_list=queue.Queue(maxsize=1)
server_list=queue.Queue(maxsize=10)



def change_degree(degree):
        return 2.5 + (10 / 180) * degree


def set_servo(degree):
        clamped = max(0, min(180, int(degree)))
        pwm.ChangeDutyCycle(change_degree(clamped))
        time.sleep(0.25)
        pwm.ChangeDutyCycle(0)
        return clamped


def capture_frames():
    while True:
        ret,frame=camera.read()
        if ret:
            ret,buffer = cv2.imencode(".jpg", frame)
            if ret:
                frame_bytes = buffer.tobytes()
            camera_list.put(frame_bytes)
            time.sleep(0.05)
  
def server_connect():            
    with connect("ws://192.168.0.189:5000") as websocket:
        print("connect is success")
        
        def receive():
                while True:        
                        byte_frame=websocket.recv()
                        server_list.put(byte_frame)

        receive=threading.Thread(target=receive)     
        receive.start()
                        
        while True:
            if not camera_list.empty():
               websocket.send(camera_list.get())
               time.sleep(0.05) 
            else:
                time.sleep(0.05)

            
def generate_frames():
        while True:
                if not server_list.empty():
                        frame_bytes = server_list.get()
                        yield (
                                b"--frame\r\n"
                                b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
                        )
                        time.sleep(0.05)


def cleanup():
        if camera.isOpened():
                camera.release()
        pwm.stop()
        GPIO.cleanup()


atexit.register(cleanup)

app = Flask(__name__)


@app.route("/")
def home():
        return render_template("index.html")


@app.route("/video_feed")
def video_feed():
        return Response(
                generate_frames(),
                mimetype="multipart/x-mixed-replace; boundary=frame",
        )


@app.route("/change/<int:value>", methods=["POST", "GET"])
def degree(value):
        moved = set_servo(value)
        if request.method == "GET":
                return f"Servo moved to {moved} degrees"
        return jsonify({"degree": moved})


if __name__ == "__main__":
        capture_frames=threading.Thread(target=capture_frames)
        server_connect=threading.Thread(target=server_connect)
        capture_frames.start()
        server_connect.start()
        app.run(host="0.0.0.0", port=5000, threaded=True)