#!/usr/bin/env python3
"""
Flask HTTPS server for the camera application.
Serves the HTML page and receives captured images via POST requests.
"""

from flask import Flask, request, jsonify, send_from_directory
import base64
import os
import threading
import time
from datetime import datetime, timedelta


app = Flask(__name__)

# Make upload folder relative to script location, not working directory
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "captured_images")

# Configuration for cleanup
MAX_IMAGES = 50
IMAGE_LIFETIME_MINUTES = 10
ENABLE_BACKGROUND_CLEANUP = False  # Set to True to enable automatic cleanup thread

# Create upload folder if it doesn't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def cleanup_old_images():
    """Remove images older than IMAGE_LIFETIME_MINUTES and keep only MAX_IMAGES newest."""
    try:
        if not os.path.exists(UPLOAD_FOLDER):
            return
        
        # Get all image files with their creation times
        image_files = []
        current_time = datetime.now()
        
        for filename in os.listdir(UPLOAD_FOLDER):
            if filename.lower().endswith(('.png', '.jpg', '.jpeg')):
                filepath = os.path.join(UPLOAD_FOLDER, filename)
                try:
                    # Get file creation time
                    file_stat = os.stat(filepath)
                    file_time = datetime.fromtimestamp(file_stat.st_ctime)
                    
                    # Check if file is older than IMAGE_LIFETIME_MINUTES
                    age_minutes = (current_time - file_time).total_seconds() / 60
                    
                    if age_minutes > IMAGE_LIFETIME_MINUTES:
                        # Delete old file
                        os.remove(filepath)
                        print(f"Deleted old image: {filename} (age: {age_minutes:.1f} minutes)")
                    else:
                        # Keep file for further processing
                        image_files.append({
                            'filename': filename,
                            'filepath': filepath,
                            'created': file_time,
                            'age_minutes': age_minutes
                        })
                except (OSError, IOError) as e:
                    print(f"Error processing file {filename}: {e}")
        
        # Sort by creation time (newest first)
        image_files.sort(key=lambda x: x['created'], reverse=True)
        
        # If we still have more than MAX_IMAGES, delete the oldest ones
        if len(image_files) > MAX_IMAGES:
            files_to_delete = image_files[MAX_IMAGES:]
            for file_info in files_to_delete:
                try:
                    os.remove(file_info['filepath'])
                    print(f"Deleted excess image: {file_info['filename']} (keeping only {MAX_IMAGES} newest)")
                except (OSError, IOError) as e:
                    print(f"Error deleting file {file_info['filename']}: {e}")
        
        remaining_count = len(image_files) - max(0, len(image_files) - MAX_IMAGES)
        if remaining_count != len(os.listdir(UPLOAD_FOLDER)):
            print(f"Cleanup complete. {remaining_count} images remaining.")
            
    except Exception as e:
        print(f"Error during cleanup: {e}")

def background_cleanup():
    """Background thread function to periodically clean up images."""
    while True:
        time.sleep(60)  # Run cleanup every minute
        cleanup_old_images()

# Start background cleanup thread only if enabled
if ENABLE_BACKGROUND_CLEANUP:
    cleanup_thread = threading.Thread(target=background_cleanup, daemon=True)
    cleanup_thread.start()
    print("Started background image cleanup thread")
else:
    print("Background cleanup disabled. Images will be cleaned up on capture and gallery view.")

@app.route('/')
def index():
    """Serve the main HTML page."""
    return send_from_directory('.', 'index.html')

@app.route('/gallery')
def gallery():
    """Serve the gallery HTML page."""
    return send_from_directory('.', 'gallery.html')

@app.route('/pop')
def pop():
    """Serve the pop HTML page."""
    return send_from_directory('.', 'pop.html')

@app.route('/capture', methods=['POST'])
def capture_image():
    """Handle image upload from the camera."""
    try:
        data = request.get_json()
        
        if not data or 'image' not in data:
            return jsonify({'error': 'No image data provided'}), 400
        
        # Extract base64 image data
        image_data = data['image']
        
        # Remove data URL prefix if present (data:image/png;base64,)
        if image_data.startswith('data:image'):
            image_data = image_data.split(',')[1]
        
        # Decode base64 image
        try:
            image_bytes = base64.b64decode(image_data)
        except Exception as e:
            return jsonify({'error': f'Invalid base64 data: {str(e)}'}), 400
        
        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"capture_{timestamp}.png"
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        
        # Save image to file
        with open(filepath, 'wb') as f:
            f.write(image_bytes)
        
        print(f"Image saved: {filepath} ({len(image_bytes)} bytes)")
        
        # Run cleanup after saving new image
        cleanup_old_images()
        
        return jsonify({
            'success': True,
            'filename': filename,
            'size': len(image_bytes),
            'message': f'Image saved as {filename}'
        })
        
    except Exception as e:
        print(f"Error processing image: {str(e)}")
        return jsonify({'error': f'Server error: {str(e)}'}), 500

@app.route('/images')
def list_images():
    """List all captured images."""
    try:
        # Run cleanup before listing images
        cleanup_old_images()
        
        images = []
        current_time = datetime.now()
        
        for filename in os.listdir(UPLOAD_FOLDER):
            if filename.lower().endswith(('.png', '.jpg', '.jpeg')):
                filepath = os.path.join(UPLOAD_FOLDER, filename)
                stat = os.stat(filepath)
                file_time = datetime.fromtimestamp(stat.st_ctime)
                age_minutes = (current_time - file_time).total_seconds() / 60
                
                images.append({
                    'filename': filename,
                    'size': stat.st_size,
                    'created': file_time.isoformat(),
                    'age_minutes': round(age_minutes, 1)
                })
        
        # Sort by creation time (newest first)
        images.sort(key=lambda x: x['created'], reverse=True)
        
        return jsonify({
            'images': images,
            'total_count': len(images),
            'max_images': MAX_IMAGES,
            'lifetime_minutes': IMAGE_LIFETIME_MINUTES
        })
        
    except Exception as e:
        return jsonify({'error': f'Error listing images: {str(e)}'}), 500

@app.route('/images/<filename>')
def get_image(filename):
    """Serve a specific captured image."""
    return send_from_directory(UPLOAD_FOLDER, filename)

