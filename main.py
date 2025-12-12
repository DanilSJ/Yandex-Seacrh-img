import json
import math
from selenium import webdriver
from selenium.webdriver.common.by import By
import os
import time
import yadisk
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import yadisk.sessions.requests_session
from urllib.parse import urlparse  # Импорт для парсинга URL


driver = webdriver.Chrome()

LOCAL_FOLDER = "download"

RESULTS_JSON = "results.json"

CONFIG_FILE = "config.json"

GOOGLE_SHEETS_CREDENTIALS_FILE = "credentials.json"
GOOGLE_SHEET_NAME = "Yandex Images Results"

def append_results_to_google_sheet():
    """Добавляет данные из файла RESULTS_JSON в Google Таблицу."""
    try:
        # Загрузка конфигурации
        config = load_config()

        # Авторизация через сервисный аккаунт
        scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
        creds = ServiceAccountCredentials.from_json_keyfile_name(GOOGLE_SHEETS_CREDENTIALS_FILE, scope)
        client = gspread.authorize(creds)

        # Получаем sheet_id из конфигурации
        sheet_id = config.get("sheet_id")
        if not sheet_id:
            print("sheet_id не указан в конфигурации.")
            return

        # Открываем Google Таблицу по ID
        sheet = client.open_by_key(sheet_id).sheet1  # Получаем первый лист

        # Чтение данных из файла RESULTS_JSON
        with open(RESULTS_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Заголовок таблицы
        headers = ["Filename", "Folder", "Link", "Domain", "img"]
        existing_headers = sheet.row_values(1)  # Чтение первой строки с заголовками

        # Добавляем заголовок, если его еще нет
        if existing_headers != headers:
            sheet.insert_row(headers, index=1)

        # Добавляем данные в таблицу
        rows_to_add = []
        for file_name, file_data in data.items():
            folder = file_data["folder"]
            links = file_data["links"]
            images = file_data["img"]

            for link, img in zip(links, images):
                domain = get_domain(link)  # Получаем домен из ссылки
                rows_to_add.append([file_name, folder, link, domain, img])

        if rows_to_add:
            sheet.append_rows(rows_to_add)

        print("Данные успешно добавлены в Google Таблицу!")
    except Exception as e:
        print(f"Ошибка при добавлении данных в Google Таблицу: {e}")

def get_domain(url):
    """Получает домен из ссылки."""
    try:
        parsed_url = urlparse(url)
        return parsed_url.netloc  # Возвращает домен (например, ru.pinterest.com)
    except Exception as e:
        print(f"Ошибка при извлечении домена из URL {url}: {e}")
        return None

def load_config():
    """Загрузка конфигурации из файла config.json."""
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Файл конфигурации {CONFIG_FILE} не найден. Проверьте путь.")
        exit(1)
    except json.JSONDecodeError:
        print(f"Ошибка при чтении файла {CONFIG_FILE}. Проверьте его формат.")
        exit(1)

def search_yandex(max_links, file, results, folder, folder_type):
    try:
        # Открытие страницы
        driver.get("https://yandex.ru/images")

        # Ожидание загрузки страницы
        time.sleep(2)

        # Нахождение элемента input type="file"
        upload_input = driver.find_element(By.CSS_SELECTOR, 'input[type="file"]')

        # Указание пути к файлу
        file_path = os.path.abspath(file)  # Преобразование в абсолютный путь

        # Отправка файла
        upload_input.send_keys(file_path)

        time.sleep(5)

        # Попробовать найти элемент `tovar`
        try:
            tovar = driver.find_element(By.XPATH,
                                        '//a[contains(@class,"CbirNavigation-TabsItem CbirNavigation-TabsItem_name_products-page")]')
            # Парсинг href
            link = tovar.get_attribute('href')
            if link:
                driver.get(link)
            time.sleep(3)

            # Вычислить количество прокруток
            scroll_count = math.ceil(max_links / 40)
            print(f"Требуется {scroll_count} прокруток для {max_links} ссылок.")

            for i in range(scroll_count):
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                print(f"Прокрутка {i + 1}/{scroll_count} выполнена.")
                time.sleep(2)  # Ждём загрузки контента после прокрутки

            # Сбор всех элементов с нужным классом
            tovar_links = driver.find_elements(By.XPATH,
                                               '//div[contains(@class,"CbirProduct CbirProduct_theme_default")]')
            image_elements = driver.find_elements(By.XPATH, '//img[contains(@class,"EThumb-Image")]')

            links = []
            images = []

            for el in tovar_links:
                if len(links) >= max_links:  # Прерываем, если достигли лимита
                    break
                try:
                    # Поиск тега <a> внутри каждого элемента
                    a_tag = el.find_element(By.TAG_NAME, 'a')
                    href = a_tag.get_attribute('href')
                    if href:
                        links.append(href)  # Добавление href в список
                except Exception as e:
                    print(f"Ошибка при обработке элемента: {e}")

            for img in image_elements:
                if len(images) >= max_links:  # Прерываем, если достигли лимита
                    break
                try:
                    src = img.get_attribute('src')
                    if src:
                        images.append(src)
                except Exception as e:
                    print(f"Ошибка при обработке изображения: {e}")

            domains = [get_domain(link) for link in links]
            results[os.path.basename(file)] = {
                'folder': folder,
                'folder_type': folder_type,
                'links': links,
                'domains': domains,  # Сохраняем домены в results
                'img': images
            }
        except Exception as e:
            try:
                tovar = driver.find_element(By.XPATH,'//a[contains(@class,"CbirNavigation-TabsItem CbirNavigation-TabsItem_name_sites-page")]')
                # Парсинг href
                link = tovar.get_attribute('href')
                if link:
                    driver.get(link)

                time.sleep(3)

                # Вычислить количество прокруток
                scroll_count = math.ceil(max_links / 40)
                print(f"Требуется {scroll_count} прокруток для {max_links} ссылок.")

                for i in range(scroll_count):
                    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    print(f"Прокрутка {i + 1}/{scroll_count} выполнена.")
                    time.sleep(2)  # Ждём загрузки контента после прокрутки

                # Сбор всех элементов с нужным классом
                tovar_links = driver.find_elements(By.XPATH,
                                                   '//a[contains(@class,"Link Link_view_default")]')
                image_elements = driver.find_elements(By.XPATH, '//a[contains(@class,"Link Thumb Thumb_hover_fade Thumb_shade Thumb_rounded Thumb_type_inline")]')

                links = []
                images = []

                for el in tovar_links:
                    if len(links) >= max_links:  # Прерываем, если достигли лимита
                        break
                    try:
                        href = el.get_attribute('href')
                        links.append(href)  # Добавление href в список
                    except Exception as e:
                        print(f"Ошибка при обработке элемента: {e}")

                for img in image_elements:
                    if len(images) >= max_links:  # Прерываем, если достигли лимита
                        break
                    try:
                        src = img.get_attribute('href')
                        if src:
                            images.append(src)
                    except Exception as e:
                        print(f"Ошибка при обработке изображения: {e}")

                domains = [get_domain(link) for link in links]
                results[os.path.basename(file)] = {
                    'folder': folder,
                    'folder_type': folder_type,
                    'links': links,
                    'domains': domains,  # Сохраняем домены в results
                    'img': images
                }
            except Exception:
                print('не смог обработать Сайт')


    finally:
        pass

def download_images_from_yadisk(TOKEN, YA_FOLDER, folder_type):
    # Создаем объект Yandex.Disk
    y = yadisk.YaDisk(token=TOKEN)

    # Проверяем токен
    if not y.check_token():
        print("Токен недействителен. Проверьте его.")
        return []

    # Убедимся, что локальная папка существует
    os.makedirs(LOCAL_FOLDER, exist_ok=True)

    # Получаем список файлов в папке
    try:
        files = y.listdir(YA_FOLDER)
    except yadisk.exceptions.PathNotFoundError:
        print(f"Папка '{YA_FOLDER}' не найдена.")
        return []

    downloaded_files = []

    # Скачиваем только изображения
    for file in files:
        if file.type == "file" and file.mime_type.startswith("image/"):
            file_name = file.name
            local_path = os.path.join(LOCAL_FOLDER, file_name)
            remote_path = f"{YA_FOLDER}/{file_name}"

            print(f"Скачивание {file_name}...")
            try:
                y.download(remote_path, local_path)
                print(f"Файл {file_name} сохранен в {local_path}")
                downloaded_files.append(local_path)
            except Exception as e:
                print(f"Не удалось скачать файл {file_name}: {e}")

    print("Загрузка завершена.")
    return downloaded_files


config = load_config()


max_links = config.get("max_links", 40)
folder = config.get("folder")
token = config.get("token")
folder_type = config.get("folder_type", "images")  # Указываем тип папки, например, "images"
files = download_images_from_yadisk(token, folder, folder_type)

# Результаты поиска
results = {}

# Для каждого загруженного файла вызываем search_yandex
for file in files:
    print(f"Обработка файла: {file}")
    search_yandex(max_links=max_links, file=file, results=results, folder=folder, folder_type=folder_type)

# Сохраняем результаты в JSON
with open(RESULTS_JSON, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=4)

print(f"Результаты сохранены в файл {RESULTS_JSON}")

append_results_to_google_sheet()

