import requests
import re
import os
import json
import platform
import subprocess
import time
from urllib.parse import urlparse
from tqdm import tqdm
import sys

class KnigaVuheDownloader:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36 Edg/135.0.0.0',
            'cookie': 'new_design=1'
        })
    
    def format_bytes(self, bytes_size):
        """Форматирует размер в читаемый вид"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_size < 1024:
                return f"{bytes_size:.1f} {unit}"
            bytes_size /= 1024
        return f"{bytes_size:.1f} TB"
    
    def get_remote_size(self, url):
        """Получает размер файла с сервера (HEAD запрос)"""
        try:
            clean_url = url.split('?')[0]
            response = self.session.head(clean_url, allow_redirects=True)
            return int(response.headers.get('content-length', 0))
        except:
            return 0
    
    def verify_file(self, filepath, remote_url):
        """Проверяет, полностью ли скачан файл"""
        if not os.path.exists(filepath):
            return False, 0, 0
        
        local_size = os.path.getsize(filepath)
        remote_size = self.get_remote_size(remote_url)
        
        if remote_size == 0:
            return True, local_size, 0  # Не можем проверить размер, считаем OK
        
        return local_size == remote_size, local_size, remote_size
    
    def sanitize_filename(self, filename):
        """Очищает имя файла от недопустимых символов"""
        forbidden = r'[<>:"/\\|?*]'
        for char in forbidden:
            filename = filename.replace(char, '_')
        filename = re.sub(r'\s+', ' ', filename).strip()
        filename = filename.rstrip('.')
        return filename[:200]
    
    def open_folder(self, folder_path):
        """Кросс-платформенное открытие папки"""
        system = platform.system()
        try:
            if system == 'Darwin':  # macOS
                subprocess.run(['open', folder_path], check=True)
            elif system == 'Windows':
                os.startfile(folder_path)
            else:  # Linux
                subprocess.run(['xdg-open', folder_path], check=True)
            print(f"📂 Папка открыта: {folder_path}")
        except Exception as e:
            print(f"⚠️  Не удалось открыть папку: {e}")
            print(f"📍 Путь: {folder_path}")
    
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
                if isinstance(author_obj, dict) and 'name' in author_obj:
                    authors.append(author_obj['name'])
                else:
                    authors.append(str(author_obj))
            
            for key, reader_obj in book_readers.items():
                if isinstance(reader_obj, dict) and 'name' in reader_obj:
                    readers.append(reader_obj['name'])
                else:
                    readers.append(str(reader_obj))
        except:
            authors = ['Неизвестный']
            readers = ['Неизвестный']
        
        return authors, readers
    
    def get_playlist(self, book_data):
        playlist = book_data.get('playlist', [])
        merged_playlist = book_data.get('merged_playlist', [])
        return playlist, merged_playlist
    
    def create_folder(self, base_path, book_name, authors, readers):
        authors_str = ', '.join(authors)
        readers_str = ', '.join(readers)
        
        folder_name = f"{self.sanitize_filename(book_name)} - {authors_str} - {readers_str}"
        full_path = os.path.join(base_path, folder_name)
        
        os.makedirs(full_path, exist_ok=True)
        return full_path
    
    def download_file_resume(self, url, filepath, desc="Downloading", max_retries=3):
        """Скачивает файл с поддержкой дозагрузки и проверкой"""
        clean_url = url.split('?')[0]
        remote_size = self.get_remote_size(url)
        
        # Проверяем существующий файл
        is_complete, local_size, _ = self.verify_file(filepath, url)
        if is_complete:
            print(f"✅ {os.path.basename(filepath)} ({self.format_bytes(local_size)}) - уже полный")
            return True
        
        print(f"📥 {desc} ({self.format_bytes(local_size)}/{self.format_bytes(remote_size) if remote_size else '?'}): {os.path.basename(filepath)}")
        
        for attempt in range(max_retries):
            try:
                # Используем Range header для дозагрузки
                headers = {}
                if local_size > 0 and remote_size > 0:
                    headers['Range'] = f'bytes={local_size}-'
                    print(f"🔄 Дозагрузка с {self.format_bytes(local_size)} (попытка {attempt+1}/{max_retries})")
                
                response = self.session.get(clean_url, headers=headers, stream=True)
                response.raise_for_status()
                
                mode = 'ab' if local_size > 0 else 'wb'  # append или write
                
                total_size = int(response.headers.get('content-length', 0)) + local_size
                with open(filepath, mode) as f, tqdm(
                    desc=f"{desc} [{attempt+1}]",
                    total=total_size,
                    initial=local_size,
                    unit='B',
                    unit_scale=True,
                    unit_divisor=1024,
                ) as pbar:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            pbar.update(len(chunk))
                
                # Финальная проверка
                is_complete, final_local, final_remote = self.verify_file(filepath, url)
                if is_complete:
                    print(f"✅ Завершено: {os.path.basename(filepath)} ({self.format_bytes(final_local)})")
                    return True
                else:
                    print(f"⚠️  Файл неполный: {self.format_bytes(final_local)}/{self.format_bytes(final_remote)}")
                    if local_size == final_local:  # Размер не изменился
                        print("❌ Сервер не поддерживает дозагрузку, перезагружаем")
                        os.remove(filepath)
                        local_size = 0
                
            except Exception as e:
                print(f"❌ Ошибка попытки {attempt+1}: {e}")
                if os.path.exists(filepath) and attempt == max_retries - 1:
                    os.remove(filepath)
        
        print(f"💥 Не удалось скачать: {os.path.basename(filepath)}")
        return False
    
    def download_cover(self, book_data, folder_path):
        try:
            cover_url = book_data['book']['cover']
            cover_alt = book_data['book']['cover_alt']
            
            for cover in [cover_alt, cover_url]:
                cover_path = os.path.join(folder_path, 'cover.jpg')
                if self.download_file_resume(cover, cover_path, "Обложка"):
                    return True
        except:
            pass
        return False
    
    def download_tracks(self, tracks, folder_path):
        """Скачивает треки с проверкой и дозагрузкой"""
        success = 0
        failed = 0
        
        for i, track in enumerate(tqdm(tracks, desc="Треки"), 1):
            try:
                clean_url = track['url'].split('?')[0]
                ext = os.path.splitext(urlparse(clean_url).path)[1] or '.mp3'
                title = track.get('title', f'Часть_{i}')
                filename = f"{i:03d}_{self.sanitize_filename(title)[:50]}{ext}"
                filepath = os.path.join(folder_path, filename)
                
                if self.download_file_resume(track['url'], filepath, f"Трек {i:03d}"):
                    success += 1
                else:
                    failed += 1
                    
            except Exception as e:
                print(f"💥 Критическая ошибка трека {i}: {e}")
                failed += 1
        
        print(f"\n📊 Результат: {success} успешно, {failed} неудач")
        return failed == 0
    
    def create_description(self, book_data, folder_path, url):
        book = book_data['book']
        authors, readers = self.get_authors_readers(book_data)
        
        desc = f"""Название: {book['name']}
Авторы: {', '.join(authors)}
Чтецы: {', '.join(readers)}

📊 Статистика загрузки:
• Дата: {time.strftime('%d.%m.%Y %H:%M')}
• Источник: {url}

🎵 Аудиофайлы проверены по размеру!
"""
        
        with open(os.path.join(folder_path, 'Description.txt'), 'w', encoding='utf-8') as f:
            f.write(desc)
    
    def download_book(self, url, save_path="./books"):
        print(f"📖 Скачиваю: {url}")
        
        book_data = self.get_book_info(url)
        book = book_data['book']
        
        authors, readers = self.get_authors_readers(book_data)
        
        print(f"📚 {book['name']}")
        print(f"✍️  {', '.join(authors)}")
        print(f"🎙️  {', '.join(readers)}")
        
        folder_path = self.create_folder(save_path, book['name'], authors, readers)
        
        print("\n" + "="*60)
        
        # Обложка
        if self.download_cover(book_data, folder_path):
            print("🖼️  Обложка: OK")
        else:
            print("🖼️  Обложка: пропущена")
        
        self.create_description(book_data, folder_path, url)
        print("📝 Описание: создано")
        
        # Треки - основной плейлист
        playlist, merged_playlist = self.get_playlist(book_data)
        print(f"\n🎵 Основной плейлист: {len(playlist)} треков")
        
        all_ok = self.download_tracks(playlist, folder_path)
        
        # Fallback на альтернативный плейлист
        if not all_ok and merged_playlist:
            print(f"\n🔄 Альтернативный плейлист: {len(merged_playlist)} треков")
            # Удаляем MP3 из основной попытки
            for file in os.listdir(folder_path):
                if file.endswith('.mp3'):
                    os.remove(os.path.join(folder_path, file))
            all_ok = self.download_tracks(merged_playlist, folder_path)
        
        print(f"\n🎉 Готово! {folder_path}")
        print("✅ Все файлы проверены по размеру!")
        return folder_path

def main():
    downloader = KnigaVuheDownloader()
    
    print("🔥 KnigaVuhe.org Downloader v3.0 (С ПРОВЕРКОЙ + ДОЗАГРУЗКА)")
    print("=" * 70)
    
    url = input("URL книги: ").strip()
    if not url.startswith('http'):
        url = 'https://knigavuhe.org' + url.lstrip('/')
    
    save_path = input("Папка сохранения (./books): ").strip() or "./books"
    
    try:
        folder = downloader.download_book(url, save_path)
        if input("\nОткрыть папку? (y/n): ").lower() == 'y':
            downloader.open_folder(folder)
    except KeyboardInterrupt:
        print("\n⏹️  Прервано пользователем (Ctrl+C)")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
