# server.py
# This is the heart of our Portfolio Generator!
# Now with Pillow for image processing!

# --- Core Libraries ---
import http.server
import socket
import cgi
import io
import zipfile
import os
import urllib.parse
import uuid
import json
import base64 # For decoding the image data

# --- Dependencies ---
# We are now using the Pillow library for image processing.
# Make sure it's installed in your virtual environment: `.venv/bin/pip install Pillow`
try:
    from PIL import Image
except ImportError:
    print("Pillow library not found. Please run '.venv/bin/pip install Pillow'")
    exit(1)

# --- Configuration ---
PORT = 5000

# --- In-Memory Cache ---
PORTFOLIO_CACHE = {}

# --- Theme Definitions ---
THEMES = {
    "default": {
        "--primary-color": "#0056D2",
        "--secondary-color": "#FF6B00",
        "--background-color": "#f0f4f8",
        "--text-color": "#333",
        "--header-text-color": "white"
    },
    "forest": {
        "--primary-color": "#228B22",
        "--secondary-color": "#FFD700",
        "--background-color": "#f0fff0",
        "--text-color": "#2F4F4F",
        "--header-text-color": "white"
    },
    "mono": {
        "--primary-color": "#333333",
        "--secondary-color": "#555555",
        "--background-color": "#f5f5f5",
        "--text-color": "#111",
        "--header-text-color": "white"
    }
}


class PortfolioServer(http.server.SimpleHTTPRequestHandler):
    
    def do_GET(self):
        parsed_path = urllib.parse.urlparse(self.path)
        path = parsed_path.path
        query = parsed_path.query

        if path == '/':
            try:
                with open('templates/form.html', 'r') as file:
                    content = file.read()
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                self.wfile.write(content.encode('utf-8'))
            except FileNotFoundError:
                self.send_error(404, "File Not Found: form.html")

        elif path.startswith('/static/'):
            safe_path = os.path.join(os.getcwd(), path[1:])
            if not os.path.abspath(safe_path).startswith(os.path.abspath(os.getcwd())):
                 self.send_error(403, "Forbidden: Access denied.")
                 return
            try:
                with open(safe_path, 'rb') as file:
                    content = file.read()
                self.send_response(200)
                self.send_header('Content-type', self.guess_type(safe_path))
                self.end_headers()
                self.wfile.write(content)
            except FileNotFoundError:
                self.send_error(404, f"Static file not found: {path}")

        elif path == '/download':
            params = urllib.parse.parse_qs(query)
            request_id = params.get('id', [None])[0]
            
            student_data = PORTFOLIO_CACHE.get(request_id)

            if not student_data:
                self.send_error(404, "Portfolio data not found or expired.")
                return

            try:
                with open('templates/portfolio.html', 'r') as f:
                    html_template = f.read()
                with open('static/portfolio.css', 'r') as f:
                    css_content = f.read()
            except FileNotFoundError:
                self.send_error(500, "Server Error: A template file is missing.")
                return
            
            # For the final ZIP, we embed the image if it exists, otherwise link to the default avatar.
            avatar_src = student_data['image_base64'] if student_data['image_base64'] else 'portfolio_avatar.svg'
            
            theme_style_block = generate_theme_style_block(student_data['theme'])

            # In the final HTML for the ZIP, the stylesheet link must be relative.
            final_html = html_template.replace('<link rel="stylesheet" href="/static/portfolio.css">', '<link rel="stylesheet" href="style.css">')
            final_html = final_html.replace('{name}', student_data['name'])
            final_html = final_html.replace('{job}', student_data['job'])
            final_html = final_html.replace('{hobby}', student_data['hobby'])
            final_html = final_html.replace('{center}', student_data['center'])
            final_html = final_html.replace('{avatar_src}', avatar_src)
            final_html = final_html.replace('{download_button}', '')
            final_html = final_html.replace('</head>', f'{theme_style_block}</head>')

            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                zip_file.writestr('index.html', final_html)
                zip_file.writestr('style.css', css_content)
                if not student_data['image_base64']:
                    with open('static/portfolio_avatar.svg', 'rb') as f_avatar:
                        zip_file.writestr('portfolio_avatar.svg', f_avatar.read())
            
            zip_data = zip_buffer.getvalue()

            if request_id in PORTFOLIO_CACHE:
                del PORTFOLIO_CACHE[request_id]

            self.send_response(200)
            self.send_header('Content-type', 'application/zip')
            self.send_header('Content-Disposition', f'attachment; filename="{student_data["name"].replace(" ", "_")}_Portfolio.zip"')
            self.send_header('Content-Length', str(len(zip_data)))
            self.end_headers()
            self.wfile.write(zip_data)

        else:
            super().do_GET()

    def do_POST(self):
        if self.path == '/generate':
            form = cgi.FieldStorage(
                fp=self.rfile,
                headers=self.headers,
                environ={'REQUEST_METHOD': 'POST'}
            )

            # --- Process Image with Pillow ---
            image_base64 = form.getvalue("imageBase64")
            processed_image_base64 = None
            if image_base64 and "base64," in image_base64:
                processed_image_base64 = process_image(image_base64)

            # --- Store form data in cache ---
            request_id = str(uuid.uuid4())
            student_data = {
                "name": form.getvalue("studentName", "A talented student"),
                "job": form.getvalue("dreamJob", "an amazing career"),
                "hobby": form.getvalue("hobby", "doing cool things"),
                "center": form.getvalue("center", "Our Awesome Center"),
                "theme": form.getvalue("theme", "default"),
                "image_base64": processed_image_base64
            }
            PORTFOLIO_CACHE[request_id] = student_data

            try:
                with open('templates/portfolio.html', 'r') as f:
                    html_template = f.read()
            except FileNotFoundError:
                self.send_error(500, "Server Error: portfolio.html is missing.")
                return

            download_url = f"/download?id={request_id}"
            download_button_html = f'<a href="{download_url}" class="download-btn">Download Website (.zip)</a>'
            
            avatar_src = processed_image_base64 or '/static/portfolio_avatar.svg'
            theme_style_block = generate_theme_style_block(student_data['theme'])

            # *** STYLING FIX FOR PREVIEW ***
            # For the preview, we MUST use an absolute path for the CSS.
            preview_html = html_template.replace('<link rel="stylesheet" href="style.css">', '<link rel="stylesheet" href="/static/portfolio.css">')
            
            preview_html = preview_html.replace('{name}', student_data['name'])
            preview_html = preview_html.replace('{job}', student_data['job'])
            preview_html = preview_html.replace('{hobby}', student_data['hobby'])
            preview_html = preview_html.replace('{center}', student_data['center'])
            preview_html = preview_html.replace('{avatar_src}', avatar_src)
            preview_html = preview_html.replace('{download_button}', download_button_html)
            preview_html = preview_html.replace('</head>', f'{theme_style_block}</head>')

            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(preview_html.encode('utf-8'))
        
        else:
            self.send_error(404, "Not Found")

def generate_theme_style_block(theme_name):
    theme_colors = THEMES.get(theme_name, THEMES['default'])
    css_rules = ":root {\n"
    for key, value in theme_colors.items():
        css_rules += f"  {key}: {value};\n"
    css_rules += "}\n"
    return f"<style>\n{css_rules}</style>"

def process_image(base64_string):
    """
    Decodes a Base64 image string, resizes, and compresses it.
    Returns a new, optimized Base64 string.
    """
    try:
        # Split the header from the actual data
        header, data = base64_string.split(',', 1)
        # Decode the data
        image_data = base64.b64decode(data)
        
        # Open the image with Pillow
        image = Image.open(io.BytesIO(image_data))
        
        # --- Image Processing ---
        # Resize the image to a max of 300x300 pixels, preserving aspect ratio
        image.thumbnail((300, 300))
        
        # Convert to RGB if it's not (e.g., RGBA from PNG) to save as JPEG
        if image.mode != 'RGB':
            image = image.convert('RGB')
            
        # Save the compressed image to an in-memory buffer
        output_buffer = io.BytesIO()
        image.save(output_buffer, format='JPEG', quality=90) # Quality 90 is a good balance
        
        # Get the bytes of the new image and re-encode to Base64
        new_image_data = output_buffer.getvalue()
        new_base64_string = base64.b64encode(new_image_data).decode('utf-8')
        
        # Return the complete Base64 string with the correct header
        return "data:image/jpeg;base64," + new_base64_string
    except Exception as e:
        print(f"Error processing image: {e}")
        return None # Return None if anything goes wrong


def get_lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 1))
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP

if __name__ == "__main__":
    # Ensure we are in the project directory
    project_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_dir)

    # Check if we are in a virtual environment
    if not os.path.exists('.venv'):
         print("\nWARNING: You are not in a virtual environment.")
         print("This project uses dependencies. Please run:")
         print("1. python3 -m venv .venv")
         print("2. .venv/bin/pip install Pillow")
         print("3. .venv/bin/python3 server.py\n")

    httpd = http.server.ThreadingHTTPServer(('0.0.0.0', PORT), PortfolioServer)
    
    lan_ip = get_lan_ip()
    print("=" * 60)
    print(" " * 20 + "SERVER IS RUNNING!")
    print("=" * 60)
    print("\n  Tell the students to open a web browser and go to this URL:")
    print(f"\n      >>>>>   http://{lan_ip}:{PORT}   <<<<<")
    print("\n  (If that doesn't work, try http://127.0.0.1:5000 on the same machine)")
    print("\n" + "=" * 60)
    print(f"\nServing files from: {os.getcwd()}")
    print(f"Press Ctrl+C to stop the server.")
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    httpd.server_close()
    print("\nServer stopped.")
