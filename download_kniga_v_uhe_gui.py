import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import requests
import re
import os
import json
import platform
import subprocess
import time
from urllib.parse import urlparse
from tqdm import tqdm
import threading
from concurrent.futures import ThreadPoolExecutor
import sys

class KnigaVuheDownloaderGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("🔥 KnigaVuhe.org Downloader v4.0")
        self.root.geometry("800x700")
        self.root.resizable(True, True)
        
        self.downloader = KnigaVuheDownloader()
        self.is_downloading = False
        self.stop_download = False
        
        self.setup_ui()
    
    def setup_ui(self):
        # Главный фрейм
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # URL
        ttk.Label(main_frame, text="URL книги:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.url_entry = ttk.Entry(main_frame, width=80)
        self.url_entry.grid(row=0, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        
        # Путь сохранения
        path_frame = ttk.Frame(main_frame)
        path_frame.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Label(path_frame, text="Папка:").pack(side=tk.LEFT)
        self.path_entry = ttk.Entry(path_frame, width=60)
        self.path_entry.pack(side=tk.LEFT, padx=(5, 5))
        ttk.Button(path_frame, text="📁 Выбрать", command=self.select_path).pack(side=tk.LEFT)
        
        # Кнопки управления
        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=2, column=0, columnspan=3, pady=10)
        
        self.download_btn = ttk.Button(btn_frame, text="🚀 Скачать книгу", 
                                     command=self.start_download)
        self.download_btn.pack(side=tk.LEFT, padx=(0, 10))
        
        self.stop_btn = ttk.Button(btn_frame, text="⏹️ Прервать", 
                                 command=self.stop_downloading, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT)
        
        ttk.Button(btn_frame, text="📂 Открыть папку", 
                  command=self.open_last_folder).pack(side=tk.LEFT, padx=(10, 0))
        
        # Прогресс
        self.progress = ttk.Progressbar(main_frame, mode='determinate')
        self.progress.grid(row=3, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)
        
        # Информация о книге
        info_frame = ttk.LabelFrame(main_frame, text="Информация о книге", padding="10")
        info_frame.grid(row=4, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=10)
        
        self.book_label = ttk.Label(info_frame, text="📚 Название: -\n✍️ Авторы: -\n🎙️ Чтецы: -\n🎵 Треков: -", 
                                  justify=tk.LEFT)
        self.book_label.pack(anchor=tk.W)
        
        # Лог
        log_frame = ttk.LabelFrame(main_frame, text="Лог загрузки", padding="5")
        log_frame.grid(row=5, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=10)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=15, width=90)
        self.log_text.pack(fill=tk.BOTH, expand=True)
        
        # Статус
        self.status_label = ttk.Label(main_frame, text="Готов к работе", foreground="green")
        self.status_label.grid(row=6, column=0, columnspan=3, pady=5)
        
        # Грид веса
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(5, weight=1)
        
        # Путь по умолчанию
        default_path = "./books"
        self.path_entry.insert(0, default_path)
    
    def log(self, message):
        """Добавляет сообщение в лог"""
        timestamp = time.strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{timestamp}] {message}\n")
        self.log_text.see(tk.END)
        self.root.update_idletasks()
    
    def update_status(self, text, color="black"):
        self.status_label.config(text=text, foreground=color)
        self.root.update_idletasks()
    
    def select_path(self):
        path = filedialog.askdirectory(initialdir=self.path_entry.get())
        if path:
            self.path_entry.delete(0, tk.END)
            self.path_entry.insert(0, path)
    
    def open_last_folder(self):
        if hasattr(self, 'last_folder') and os.path.exists(self.last_folder):
            self.downloader.open_folder(self.last_folder)
    
    def start_download(self):
        if self.is_downloading:
            return
        
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showerror("Ошибка", "Введите URL книги!")
            return
        
        if not url.startswith('http'):
            url = 'https://knigavuhe.org' + url.lstrip('/')
        
        path = self.path_entry.get().strip()
        if not path:
            messagebox.showerror("Ошибка", "Выберите папку для сохранения!")
            return
        
        self.is_downloading = True
        self.stop_download = False
        
        self.download_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.progress['value'] = 0
        self.log_text.delete(1.0, tk.END)
        
        # Запуск в отдельном потоке
        thread = threading.Thread(target=self.download_thread, args=(url, path))
        thread.daemon = True
        thread.start()
    
    def stop_downloading(self):
        self.stop_download = True
        self.log("⏹️ Прерывание загрузки...")
        self.update_status("Прерывание...", "orange")
    
    def download_thread(self, url, save_path):
        try:
            self.log(f"📖 Начинаю скачивание: {url}")
            self.update_status("Загрузка информации о книге...", "blue")
            
            folder = self.downloader.download_book(url, save_path, self)
            
            self.last_folder = folder
            self.log(f"🎉 Готово! Папка: {folder}")
            self.update_status("Готово!", "green")
            
        except Exception as e:
            self.log(f"💥 Ошибка: {e}")
            self.update_status(f"Ошибка: {e}", "red")
            import traceback
            self.log(traceback.format_exc())
        
        finally:
            self.is_downloading = False
            self.download_btn.config(state=tk.NORMAL)
            self.stop_btn.config(state=tk.DISABLED)
    
    def on_closing(self):
        if self.is_downloading:
            if messagebox.askokcancel("Выход", "Идёт загрузка. Прервать?"):
                self.stop_download = True
                self.root.destroy()
        else:
            self.root.destroy()

class KnigaVuheDownloader:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'cookie': 'new_design=1'
        })
    
    def format_bytes(self, bytes_size):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_size < 1024:
                return f"{bytes_size:.1f} {unit}"
            bytes_size /= 1024
        return f"{bytes_size:.1f} TB"
    
    def get_remote_size(self, url):
        try:
            clean_url = url.split('?')[0]
            response = self.session.head(clean_url, allow_redirects=True)
            return int(response.headers.get('content-length', 0))
        except:
            return 0
    
    def verify_file(self, filepath, remote_url):
        if not os.path.exists(filepath):
            return False, 0, 0
        local_size = os.path.getsize(filepath)
        remote_size = self.get_remote_size(remote_url)
        return local_size == remote_size, local_size, remote_size
    
    def sanitize_filename(self, filename):
        forbidden = r'[<>:"/\\|?*]'
        for char in forbidden:
            filename = filename.replace(char, '_')
        filename = re.sub(r'\s+', ' ', filename).strip()
        filename = filename.rstrip('.')
        return filename[:200]
    
    def open_folder(self, folder_path):
        system = platform.system()
        try:
            if system == 'Darwin':
                subprocess.run(['open', folder_path], check=True)
            elif system == 'Windows':
                os.startfile(folder_path)
            else:
                subprocess.run(['xdg-open', folder_path], check=True)
        except:
            pass
    
    def get_book_info(self, url):
        response = self.session.get(url)
        response.raise_for_status()
        html = response.text
        
        json_match = re.search(r'BookController\.enter\((.*?)\);', html, re.DOTALL)
        if not json_match:
            raise Exception("Не найден JSON с данными книги")
        
        json_str = json_match.group(1)
        json_str = re.sub(r'\\u0000', '', json_str)
        book_data = json.loads(json_str)
        return book_data
    
    def get_authors_readers(self, data):
        authors = []
        readers = []
        try:
            book_authors = data['book']['authors']
            book_readers = data['book']['readers']
            for key, author_obj in book_authors.items():
                authors.append(author_obj.get('name', str(author_obj)))
            for key, reader_obj in book_readers.items():
                readers.append(reader_obj.get('name', str(reader_obj)))
        except:
            authors = ['Неизвестный']
            readers = ['Неизвестный']
        return authors, readers
    
    def download_book(self, url, save_path, gui=None):
        book_data = self.get_book_info(url)
        book = book_data['book']
        authors, readers = self.get_authors_readers(book_data)
        
        if gui:
            gui.book_label.config(text=f"📚 {book['name']}\n✍️ {', '.join(authors)}\n🎙️ {', '.join(readers)}\n🎵 {len(book_data.get('playlist', []))} треков")
            gui.log(f"📚 Найдена книга: {book['name']}")
        
        authors_str = ', '.join(authors)
        readers_str = ', '.join(readers)
        folder_name = f"{self.sanitize_filename(book['name'])} - {authors_str} - {readers_str}"
        folder_path = os.path.join(save_path, folder_name)
        os.makedirs(folder_path, exist_ok=True)
        
        if gui:
            gui.log(f"📁 Создан каталог: {folder_name}")
        
        # Обложка
        try:
            cover_url = book_data['book']['cover_alt'] or book_data['book']['cover']
            cover_path = os.path.join(folder_path, 'cover.jpg')
            if self.download_file_resume(cover_url, cover_path, "Обложка", gui):
                if gui: gui.log("🖼️ Обложка скачана")
        except:
            pass
        
        # Описание
        self.create_description(book_data, folder_path, url)
        if gui: gui.log("📝 Описание создано")
        
        # Треки
        playlist, merged_playlist = self.get_playlist(book_data)
        
        if gui:
            gui.log(f"🎵 Основной плейлист: {len(playlist)} треков")
        
        success = self.download_tracks(playlist, folder_path, gui)
        
        if not success and merged_playlist and gui:
            gui.log(f"🔄 Пробую альтернативный плейлист: {len(merged_playlist)}")
            for file in os.listdir(folder_path):
                if file.endswith('.mp3'):
                    os.remove(os.path.join(folder_path, file))
            success = self.download_tracks(merged_playlist, folder_path, gui)
        
        return folder_path
    
    def get_playlist(self, book_data):
        return book_data.get('playlist', []), book_data.get('merged_playlist', [])
    
    def download_file_resume(self, url, filepath, desc, gui=None):
        clean_url = url.split('?')[0]
        remote_size = self.get_remote_size(url)
        
        is_complete, local_size, _ = self.verify_file(filepath, url)
        if is_complete:
            if gui: gui.log(f"✅ {os.path.basename(filepath)} - уже полный")
            return True
        
        for attempt in range(3):
            try:
                headers = {}
                if local_size > 0 and remote_size > 0:
                    headers['Range'] = f'bytes={local_size}-'
                
                response = self.session.get(clean_url, headers=headers, stream=True)
                response.raise_for_status()
                
                mode = 'ab' if local_size > 0 else 'wb'
                with open(filepath, mode) as f:
                    for chunk in response.iter_content(8192):
                        if chunk and not (gui and gui.stop_download):
                            f.write(chunk)
                
                is_complete, final_size, remote_size = self.verify_file(filepath, url)
                if is_complete:
                    if gui: gui.log(f"✅ {desc}: {os.path.basename(filepath)} ({self.format_bytes(final_size)})")
                    return True
                local_size = final_size
                
            except Exception as e:
                if gui: gui.log(f"⚠️ {desc} (попытка {attempt+1}): {e}")
        
        return False
    
    def download_tracks(self, tracks, folder_path, gui=None):
        total = len(tracks)
        for i, track in enumerate(tracks):
            if gui and gui.stop_download:
                return False
            
            try:
                clean_url = track['url'].split('?')[0]
                ext = os.path.splitext(urlparse(clean_url).path)[1] or '.mp3'
                title = track.get('title', f'Часть_{i+1}')
                filename = f"{i+1:03d}_{self.sanitize_filename(title)[:50]}{ext}"
                filepath = os.path.join(folder_path, filename)
                
                self.download_file_resume(track['url'], filepath, f"Трек {i+1}", gui)
                
                if gui:
                    progress = ((i+1) / total) * 100
                    gui.progress['value'] = progress
                    gui.root.update_idletasks()
            
            except Exception as e:
                if gui: gui.log(f"💥 Трек {i+1}: {e}")
                return False
        return True
    
    def create_description(self, book_data, folder_path, url):
        book = book_data['book']
        authors, readers = self.get_authors_readers(book_data)
        desc = f"""Название: {book['name']}
Авторы: {', '.join(authors)}
Чтецы: {', '.join(readers)}

📊 Скачано: {time.strftime('%d.%m.%Y %H:%M')}
📁 Источник: {url}
"""
        with open(os.path.join(folder_path, 'Description.txt'), 'w', encoding='utf-8') as f:
            f.write(desc)

def main():
    root = tk.Tk()
    app = KnigaVuheDownloaderGUI(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()

if __name__ == "__main__":
    main()
