##api_http.py##

# Role of API : Receive the input audio and direction from user + Convert input into inst_audio + Return inst_audio to user
# Data Flow of API : User's Internet browser -> api.py run "run_in_api" function
# -> pipeline.py is activated -> return dictionary s to api.py -> extract s["rendred_audio"] -> return to User's Internet browser
# API works by STEP1~4 below. 
'''
STEP1 : "Publish" api.py to internet users.("External process" of api.py)
Enter the commands below in the terminal of api.py's location
    (bash) pip install fastapi uvicorn
    (bash) uvicorn api:app --host 0.0.0.0 --port 1000
    * You can replace "uvicorn~~" with"python3 api.py". The result is same.
Result of STEP1 : 
Internet link "http://public_IP_of_api_server/" becomes the API endpoint
=> For now, the API browser link is : http://211.188.59.35:1000/

STEP2~4 :"Internal process" of app.post in this python code.
STEP2 : Receive input and direction from user (user_voice.wav , instrument, key_mode, text)
STEP3 : Feed input informations to run pipeline.py, and then get the output.wav
STEP4 : Return output.wav and summary.json to user.
'''

from fastapi import FastAPI, Request, File, Form, UploadFile, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import os, logging, traceback
import uuid
import asyncio
import shutil
import subprocess
import uvicorn
import zipfile
from modules.pipeline_full_withpiano import FullV2IPipeline



app = FastAPI()
#app.get("/") = The default http Page of API
#app.get("/", response_class=HTMLResponse)의 바로 아래줄에 async def root()가 위치해야하며, 그 사이에 다른 code line은 없어야함.
@app.get("/", response_class=HTMLResponse) # Default HTML page of http://211.188.59.35:1000/
async def root():
    now = datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d %H:%M:%S")
    print(f"New user opened API : Korea UTC {now}") 
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <title>Melodizr AI Upload</title>
        <style>
            body {
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                background: linear-gradient(180deg, #1e293b, #0f172a);
                color: #f1f5f9;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
            }
            .container {
                background-color: #1e293b;
                padding: 30px;
                border-radius: 15px;
                box-shadow: 0 0 20px rgba(0,0,0,0.3);
                width: 420px;
                text-align: center;
            }
            h2 {
                color: #38bdf8;
                margin-bottom: 20px;
            }
            label {
                display: block;
                margin-top: 15px;
                text-align: left;
                font-weight: 500;
            }
            input[type="text"], input[type="file"] {
                width: 100%;
                padding: 10px;
                border: none;
                border-radius: 8px;
                margin-top: 5px;
                font-size: 14px;
            }
            input[type="submit"] {
                margin-top: 25px;
                background-color: #38bdf8;
                color: #0f172a;
                font-weight: bold;
                padding: 10px 20px;
                border: none;
                border-radius: 8px;
                cursor: pointer;
                width: 100%;
                transition: background-color 0.2s;
            }
            input[type="submit"]:hover {
                background-color: #0ea5e9;
            }
            .valid-button {
                margin-left: 10px;
                padding: 5px 10px;
                cursor: pointer;
                background-color: #0ea5e9;
                color: white;
                border: none;
                border-radius: 5px;
            }
            .footer {
                margin-top: 20px;
                font-size: 12px;
                color: #94a3b8;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <h2>🎵 Melodizr API 🎶</h2>
            <p style="color: white; font-size: 14px;">API update : 12/02 , MVP update : 12/01</p>
            <form action="/melodizr_api/" enctype="multipart/form-data" method="post">
                <label for="instrument">Instrument:</label>
                <input type="text" id="instrument" name="instrument" placeholder="e.g. guitar | piano" required>

                <label for="key_mode">Key Mode:</label>
                <input type="text" id="key_mode" name="key_mode" placeholder="e.g. auto | off | hint | chromatic" required>

                <label for="key_hint">Key Hint:</label>
                <input type="text" id="key_hint" name="key_hint" placeholder="e.g. C major | A# Dorian" required>
                
                <label for="text_prompt">Text Prompt:
                    <!-- 버튼 추가 -->
                    <button type="button" class="valid-button" onclick="openValidExample()">Valid text example</button>
                </label>
                <input type="text" id="text_prompt" name="text_prompt" placeholder="Enter the overall information of mood/inst/key" required>

                <label for="audio">Upload Audio (.wav):</label>
                <input type="file" id="audio" name="audio" accept=".wav" required>
                
                <label for="wav_only">Return Wav only (Ignore summary.json):</label>
                <input type="checkbox" id="wav_only" name="wav_only" value="true">

                <input type="submit" value="Send to Melodizr AI">
            </form>

            <div class="footer">
                <p>Server: 211.188.59.35:1000</p>
            </div>
        </div>

        <script>
            function openValidExample() {
                const newWin = window.open('', '_blank', 'width=600,height=400');
                newWin.document.write(`
                    <html>
                    <head>
                        <title>Valid Text Examples</title>
                        <style>
                            body { font-family: Arial, sans-serif; padding: 20px; }
                            table { border-collapse: collapse; width: 100%; }
                            th, td { border: 1px solid black; padding: 8px; text-align: left; }
                            th { background-color: #f2f2f2; }
                        </style>
                    </head>
                    <body>
                        <h2>Valid Text Examples</h2>
                    <table border="1">
                        <tr>
                            <th>Instrument</th>
                            <th>Text Prompt</th>
                            <th>Output Timbre</th>
                        </tr>
                        <tr>
                            <td>guitar</td>
                            <td>metal, distorted, highgain</td>
                            <td>Metal Guitar</td>
                        </tr>
                        <tr>
                            <td>guitar</td>
                            <td>rock, overdrive</td>
                            <td>Rock Guitar</td>
                        </tr>
                        <tr>
                            <td>guitar</td>
                            <td>jazz, mellow</td>
                            <td>Jazz Guitar</td>
                        </tr>
                        <tr>
                            <td>piano</td>
                            <td>wet keywords<br>(wet, hall, reverb, ambient, concert, space, room, cathedral)</td>
                            <td>Wet Piano(Steinway_D274.sf2)</td>
                        </tr>
                        <tr>
                            <td>piano</td>
                            <td>No wet keyword</td>
                            <td>Dry Piano(Steinway_C.sf2)</td>
                        </tr>
                        <tr>
                            <td>bass</td>
                            <td></td>
                            <td>Bass(FluidR3_GM.sf2)</td>
                        </tr>
                        <tr>
                            <td>violin</td>
                            <td></td>
                            <td>Violin(FluidR3_GM.sf2)</td>
                        </tr>
                        <tr>
                            <td>Else Case</td>
                            <td>No Text</td>
                            <td>Instrument, key-mode, key-hint decides the output</td>
                        </tr>
                    </table>
                    </body>
                    </html>
                `);
                newWin.document.close();
            }
        </script>
    </body>
    </html>
    """


# Construct the MVP AI model
ROOT = Path(__file__).resolve().parent # ROOT = the folder that includes this api.py file

# Make the log folder to archive the error during API running.
os.makedirs("api_log", exist_ok=True)
logging.Formatter.converter = lambda *args: \
    datetime.now(ZoneInfo("Asia/Seoul")).timetuple() #Log will include the Korean time information when that error occured.
logging.basicConfig(
    filename="api_log/error_log.txt",
    level=logging.ERROR,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

#app.post("melodizr_api/") = http접속에 성공한 뒤, MVP pipeline의 run함수를 불러오는 sub-API
@app.post("/melodizr_api/") # Publish the timbre conversion process at link : http://211.188.59.35:1000/melodizr_api/
async def melodizr_api(
    # STEP2 : Receive input and direction from user (user_voice.wav , instrument, key_mode, text)
    background_tasks: BackgroundTasks,
    audio: UploadFile = File(...), # Read the user's http input whose name=="audio" 
    instrument: str = Form("guitar"), # Read the user's http input whose name=="instrument". Empty input returns "guitar"
    key_mode: str = Form("off"), # Read the user's http input whose name=="key_mode". Empty input returns "off"
    key_hint : str = Form(None), # Read the user's http input whose name=="key_hint". Empty input returns None
    text_prompt: str = Form(None), # Read the user's http input whose name="txt". Empty input returns None.
    wav_only: str = Form(None), # Read whether user checked "wav_only" checkbox in http endpoint.
    ):
    try:
        audio_id = str(uuid.uuid4())
        # uuid gives random temporal name to input_audio. The random name is 36-length string including 32 hexadigits + 4 hyphens
        # This step prevents the name-conflict between multiple users use the api simultanously.
        TEMP_ROOT = "./api_temp" # Temporary folder to save input.wav until the timbre conversion process is finished.
        os.makedirs(TEMP_ROOT, exist_ok=True)
        in_path = Path(os.path.join(TEMP_ROOT, f"{audio_id}_input.wav"))
        out_path = Path(TEMP_ROOT) / f"{audio_id}"
        summary_file = out_path / "summary.json"
        #in_path = User's voice input saved with uuid4
        #out_path = Folder to temporaly save pre-processed input voice, midi, rendered output 
        with open(in_path, "wb") as f:
            shutil.copyfileobj(audio.file, f) #save user's audio at in_path, with uuid name.
            
        # STEP3 : Run AI code and Return the path of generated output audio.
        in_path = Path(in_path)
        out_path = Path(out_path)
        pipeline = FullV2IPipeline(
            key_mode=key_mode,
            key_hint=key_hint,
            text_prompt=text_prompt,
            )
        # V2IPipeline.__init__.attributes = (key_mode, key_hint, text_prompt)
        # V2IPipeline.run() input arguments = (audio_path, output_dir, summary_path, instrument)
        s = pipeline.run(audio_path=in_path, output_dir=out_path, summary_path=summary_file, instrument =instrument)
        '''
        s = output of pipeline.run() = dict{
            "input_audio": str(audio_path),
            "preprocessed_audio": str(preprocessed_path),
            "midi": str(midi_path),
            "key_corrected_midi": str(keycorr_path),
            "detected_key": key_result.key_string,
            "key_detect_source": getattr(key_result, "source", None),
            "key_detect_confidence": float(getattr(key_result, "confidence", 0.0) or 0.0),
            "key_mode": self.key_mode,
            "key_hint": self.key_hint,
            "preprocess_metadata": preprocess_meta,
            "rendered_audio": str(rendered_audio),
            "render_metadata": render_meta,
            "gm_program": int(program_num),
            "gm_instrument": program_name,
            "basic_pitch_events": int(len(_basic_events)),
            "basic_pitch_notes": int(len(_notes)),
            "basic_pitch_stats": note_stats,
            "key_correction_fallback": key_fallback_used,
            "text_prompt": self.text_prompt,
            "parsed_instrument": parsed_instrument,
            "parsed_key_hint": parsed_key_hint,
            "clap_embedding": clap_embed_path,
            "fx_params": fx_params,
            "preset": preset_name,
            "timings_sec": timings,
        }
        '''
        
        rendered_audio_path = s["rendered_audio"]
        if not os.path.exists(rendered_audio_path):
            return JSONResponse(status_code=500, content={"[API] Rendering failed."})
        
        # API server's Disk(SSD) is not enough to archive all audio and intermediate MIDI permanently.
        # The "cleanup function" below will eliminate all audio, after output sent to user's http interface
        def cleanup_files():
            for item in Path(TEMP_ROOT).iterdir():
                if audio_id in item.name:
                    try:
                        if item.is_file():
                            item.unlink()          # delete temp files(audio, mid)
                            print(f"[API] Deleted Temp file: {item}")
                        elif item.is_dir():
                            shutil.rmtree(item)    # delete temp folders
                            print(f"[API] Deleted Temp folder: {item}")
                    except Exception as e:
                        print(f"[API] Failed to delete temp file {item}: {e}")
                else:
                    pass    
        background_tasks.add_task(cleanup_files) # This function will delete all temp_files in final step of "FileResponse" below
        
        # STEP4 : Return output
        if wav_only == "true": # If user checked "wav_only checkbox" in http endpoint, this if-loop runs.
            out_to_user = FileResponse(
                path=rendered_audio_path,
                media_type="audio/wav",
                filename=f"Output_{audio.filename}",
                background=background_tasks
                )
        else : 
            # If user didnt check the box, => "wav_only==None" => Return zip composed of "output.wav" and "summary.json"
            zip_path = Path(os.path.join(TEMP_ROOT, f"{audio_id}.zip"))
            with zipfile.ZipFile(zip_path, "w") as zipf:
                zipf.write(rendered_audio_path, f"output_{audio.filename}") #Add output.wav into output.zip
                zipf.write(summary_file, os.path.basename(summary_file)) #Add output_summary.json into output.zip
            out_to_user = FileResponse(
                path=zip_path,
                media_type="application/zip",
                filename=f"Output_{audio.filename.split('.')[0]}.zip", #split('.')[0] eliminate ".wav" str from input name 
                background = background_tasks
                )  
            
        print(f"[API] Hum-to-{instrument} conversion finished.")
        print(f"[API] ! Congrats ! output rendered from '{audio.filename}' has been sent to user's browser.")
        return out_to_user
    except Exception as e:
        tb_str = traceback.format_exc()
        logger.exception(f"Error in app_post_melodizr_api : {str(e)}") 
        #Save error history((traceback) into "logger" directory defined above.
        return { # Return the error log to user's webpage
            "status": "error",
            "message": str(e),
            "traceback": tb_str,
            "Korea_time" : datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d %H:%M:%S")
            }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=1000) 
# (REMIND) Before run this python code, you must do STEP1 firstly. #
# User can access this api in link : http://server_computer_IP:port/
# For now, the link is http://211.188.59.35:1000/

# To shut down API and restart it, enter terminal commands below at the location of api.py
'''
!netstat -tulnp | grep 1000  # Get PID of api process using port 1000
!kill -9 <PID>               # shut down the api
!uvicorn api:app --host 0.0.0.0 --port 1000  #Re-open the api to http brower users
'''
# API code end #