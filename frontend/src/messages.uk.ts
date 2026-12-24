import type { Dictionary } from "./messages";

export const UKRAINIAN: Dictionary = {
  "The explanation request could not be completed. Choose the question again to retry.":
    "Не вдалося отримати пояснення. Виберіть запитання ще раз.",
  "Explanation request failed. Choose the question again to retry.":
    "Не вдалося отримати пояснення. Виберіть запитання ще раз.",
  "Generating explanation: {label}": "Готуємо пояснення: {label}",
  "Generating explanation.": "Готуємо пояснення.",
  "AI explanation ready.": "Пояснення від ШІ готове.",
  "Built-in explanation ready. Live AI is unavailable.":
    "Вбудоване пояснення готове. ШІ зараз недоступний.",
  "Explanation unavailable. Choose the question again to retry.":
    "Пояснення недоступне. Виберіть запитання ще раз.",
  "Updating — this result still belongs to the previous inputs.":
    "Оновлюємо. Цей результат ще для попередніх даних.",
  "Previous result — fix the changed inputs to update it.":
    "Це попередній результат. Виправте змінені поля, щоб оновити його.",
  "Previous result — the new rate could not be loaded.":
    "Це попередній результат. Новий курс не завантажився.",
  "We could not reach the server. Your trips are still on this device.":
    "Немає зв’язку із сервером. Ваші подорожі лишилися на цьому пристрої.",
  "The trips saved in this browser are damaged, so a new one cannot be added.":
    "Збережені в цьому браузері подорожі пошкоджено, тому нову додати не можна.",
  "This browser does not allow saving on the device.":
    "Цей браузер не дозволяє зберігати на пристрої.",
  "This browser already keeps {count} trips. Remove one in Saved first.":
    "У цьому браузері вже збережено подорожей: {count}. Спочатку видаліть одну в розділі «Збережене».",
  "This browser has no room left to save the trip.":
    "У цьому браузері не лишилося місця, щоб зберегти подорож.",
  "Open it in Saved": "Відкрити у «Збереженому»",
  "Trip saved on this device.": "Подорож збережено на цьому пристрої.",
  Saved: "Збережено",
  "Remove this trip from this browser?": "Видалити цю подорож із браузера?",
  "The trip could not be removed.": "Не вдалося видалити подорож.",
  "Trip removed from this device.": "Подорож видалено з цього пристрою.",
  "Draft removed from this device.": "Чернетку видалено з цього пристрою.",
  "The trips saved in this browser could not be read.":
    "Не вдалося прочитати подорожі, збережені в цьому браузері.",
  "This browser does not allow saving. Sign in to keep trips in an account.":
    "Цей браузер не дозволяє зберігати. Увійдіть, щоб тримати подорожі в обліковому записі.",
  "{moved} of {total} trips moved. The rest stay here: {problem}":
    "Перенесено подорожей: {moved} з {total}. Решта лишається тут: {problem}",
  "Shared.": "Надіслано.",
  "Sharing did not work here. Save the picture and send it yourself.":
    "Поділитися звідси не вдалося. Збережіть картинку й надішліть її самі.",
  "Browser storage could not be updated. Your converter still works and no data was sent to the server.":
    "Не вдалося оновити сховище браузера. Конвертер працює, на сервер нічого не надіслано.",
  "No country": "Без країни",
  Today: "Сьогодні",
  Yesterday: "Учора",
  "No saved currencies yet.": "Збережених валют ще немає.",
  Currency: "Валюта",
  "Saved {date}": "Збережено {date}",
  "Use as source": "Взяти як свою валюту",
  "Use {code} as source currency": "Взяти {code} як свою валюту",
  "Use as destination": "Взяти як валюту подорожі",
  "Use {code} as destination currency": "Взяти {code} як валюту подорожі",
  Remove: "Видалити",
  "{code} removed from this browser.": "{code} видалено з цього браузера.",
  "Remove saved currency: {code}": "Видалити збережену валюту: {code}",
  "No saved pairs yet. Save one after a conversion.":
    "Збережених пар ще немає. Збережіть пару після конвертації.",
  "Convert a pair": "Конвертувати",
  "{source} to {destination}": "{source} → {destination}",
  "Use pair": "Відкрити пару",
  "Use pair: {pair}": "Відкрити пару: {pair}",
  Compare: "Порівняти",
  "Compare destination: {country}": "Порівняти напрямок: {country}",
  "Reverse pair": "Обернути пару",
  "Reverse pair: {pair}": "Обернути пару: {pair}",
  "Removed from saved.": "Видалено зі збереженого.",
  "Remove saved pair: {pair}": "Видалити збережену пару: {pair}",
  "No saved places yet. Save a country or city from Explore.":
    "Збережених місць ще немає. Збережіть країну чи місто в розділі «Огляд».",
  "Explore destinations": "Переглянути напрямки",
  City: "Місто",
  Country: "Країна",
  "{code} · Saved {date}": "{code} · збережено {date}",
  Convert: "Конвертувати",
  "Convert for {place}": "Конвертувати для місця: {place}",
  "Compare destination: {place}": "Порівняти напрямок: {place}",
  Plan: "Спланувати",
  "Plan destination: {place}": "Спланувати подорож: {place}",
  "City profile": "Гід містом",
  "Open city profile: {place}": "Відкрити гід містом: {place}",
  "Place removed from this browser.": "Місце видалено з цього браузера.",
  "Remove saved place: {place}": "Видалити збережене місце: {place}",
  "Past rate of {date}": "Минулий курс на {date}",
  "Rate of {date}": "Курс на {date}",
  "No recent conversions yet.": "Нещодавніх конвертацій ще немає.",
  "Start a conversion": "Почати конвертацію",
  "{amount} {source} to {destination}": "{amount} {source} → {destination}",
  Repeat: "Повторити",
  "Repeat conversion: {conversion}": "Повторити конвертацію: {conversion}",
  "Plan again": "Спланувати знову",
  "Plan destination from {amount} {source} to {country}":
    "Спланувати подорож: {amount} {source}, {country}",
  Swap: "Поміняти місцями",
  "Swap conversion: {conversion}": "Обернути конвертацію: {conversion}",
  "Recent conversion removed.": "Нещодавню конвертацію видалено.",
  "Remove recent conversion: {conversion}": "Видалити нещодавню конвертацію: {conversion}",
  "Account data remains available. Browser storage is unavailable, so browser-only history is disabled.":
    "Дані облікового запису доступні. Сховище браузера недоступне, тому історії в браузері немає.",
  "Browser storage is unavailable. Saved pairs and recent history are disabled; conversion still works.":
    "Сховище браузера недоступне. Збережені пари й історія не працюють, конвертація працює.",
  "Account data remains available. Some browser-only recent history was unreadable and has been ignored.":
    "Дані облікового запису доступні. Частину історії в браузері не вдалося прочитати, її пропущено.",
  "Some local saved data was unreadable or outdated and has been ignored. Nothing was sent to the server.":
    "Частину збережених у браузері даних не вдалося прочитати або вони застарілі, їх пропущено. На сервер нічого не надіслано.",
  "Saved items are ready.": "Збережене готове.",
  "{count} currencies are kept only in this browser until you move them.": [
    "{count} валюта зберігається лише в цьому браузері, доки ви її не перенесете.",
    "{count} валюти зберігаються лише в цьому браузері, доки ви їх не перенесете.",
    "{count} валют зберігаються лише в цьому браузері, доки ви їх не перенесете.",
  ],
  "{count} places are kept only in this browser until you move them.": [
    "{count} місце зберігається лише в цьому браузері, доки ви його не перенесете.",
    "{count} місця зберігаються лише в цьому браузері, доки ви їх не перенесете.",
    "{count} місць зберігаються лише в цьому браузері, доки ви їх не перенесете.",
  ],
  "{code} is already saved in this browser.": "{code} уже збережено в цьому браузері.",
  "{code} saved in this browser.": "{code} збережено в цьому браузері.",
  "Saved currencies cleared from this browser.": "Збережені валюти видалено з цього браузера.",
  "Moving currencies to your account…": "Переносимо валюти до облікового запису…",
  "There was nothing to move.": "Переносити нічого.",
  "Moved {count} currencies to your account.": [
    "До облікового запису перенесено {count} валюту.",
    "До облікового запису перенесено {count} валюти.",
    "До облікового запису перенесено {count} валют.",
  ],
  "Currencies were saved to your account, but the browser copies could not be cleared.":
    "Валюти збережено в обліковому записі, але копії в браузері не вдалося видалити.",
  "That did not work. Your currencies are still in this browser; try again.":
    "Не вийшло. Ваші валюти досі в цьому браузері, спробуйте ще раз.",
  "Saved pairs cleared from this browser.": "Збережені пари видалено з цього браузера.",
  "Saved places cleared from this browser.": "Збережені місця видалено з цього браузера.",
  "Recent conversions cleared from this browser.":
    "Нещодавні конвертації видалено з цього браузера.",
  "Recent history cleared from this browser.": "Історію видалено з цього браузера.",
  "Moving places to your account…": "Переносимо місця до облікового запису…",
  "Moved {count} places to your account.": [
    "До облікового запису перенесено {count} місце.",
    "До облікового запису перенесено {count} місця.",
    "До облікового запису перенесено {count} місць.",
  ],
  "Places were saved to your account, but the browser copies could not be cleared.":
    "Місця збережено в обліковому записі, але копії в браузері не вдалося видалити.",
  "That did not work. Your places are still in this browser; try again.":
    "Не вийшло. Ваші місця досі в цьому браузері, спробуйте ще раз.",
  "Remove saved pair": "Видалити збережену пару",
  "Save pair": "Зберегти пару",
  "Pair saved to account": "Пару збережено в обліковому записі",
  "Save pair to account": "Зберегти пару в обліковому записі",
  "Saved to account": "Збережено в обліковому записі",
  "Save to account": "Зберегти в обліковому записі",
  "Saving pair to your account…": "Зберігаємо пару в обліковому записі…",
  "Saved to your account.": "Збережено у вашому обліковому записі.",
  "This pair is already saved to your account.":
    "Цю пару вже збережено у вашому обліковому записі.",
  "The pair could not be saved to your account. Your conversion is unchanged.":
    "Не вдалося зберегти пару в обліковому записі. Конвертація не змінилася.",
  "Saved pairs are unavailable because browser storage is blocked. Conversion still works.":
    "Збережені пари недоступні, бо сховище браузера заблоковано. Конвертація працює.",
  "The pair could not be saved because browser storage is unavailable.":
    "Не вдалося зберегти пару: сховище браузера недоступне.",
  "Saved in this browser.": "Збережено в цьому браузері.",
  "Save place: {place}": "Зберегти місце: {place}",
  Save: "Зберегти",
  "My places is unavailable because browser storage is blocked.":
    "«Мої місця» недоступні, бо сховище браузера заблоковано.",
  "Place could not be saved because browser storage is unavailable.":
    "Не вдалося зберегти місце: сховище браузера недоступне.",
  "Place saved in this browser.": "Місце збережено в цьому браузері.",
  "Place saved to account: {place}": "Місце збережено в обліковому записі: {place}",
  "Save place to account: {place}": "Зберегти місце в обліковому записі: {place}",
  "Saving place to your account…": "Зберігаємо місце в обліковому записі…",
  "Place saved to your account.": "Місце збережено у вашому обліковому записі.",
  "This place is already saved to your account.":
    "Це місце вже збережено у вашому обліковому записі.",
  "The place could not be saved to your account. Nothing was removed from this device.":
    "Не вдалося зберегти місце в обліковому записі. З цього пристрою нічого не видалено.",
  "Your browser-local saved pairs could not be synced. They remain on this device.":
    "Не вдалося синхронізувати збережені в браузері пари. Вони лишилися на цьому пристрої.",
  "Refresh offline copy": "Оновити офлайн-копію",
  "Save trip for offline": "Зберегти подорож офлайн",
  "Not saved on this device yet.": "На цьому пристрої ще не збережено.",
  "Your trip changed after you saved this copy. Refresh it before you go.":
    "Подорож змінилася після збереження копії. Оновіть копію перед поїздкою.",
  "Saved on this device more than a day ago. Refresh it before you go.":
    "Збережено на цьому пристрої понад добу тому. Оновіть копію перед поїздкою.",
  "Saved on this device. It is a copy and does not update itself.":
    "Збережено на цьому пристрої. Це копія, сама вона не оновлюється.",
  "Saving on this device…": "Зберігаємо на цьому пристрої…",
  "Could not save it on this device. Your trip was not changed; you can download a file instead.":
    "Не вдалося зберегти на цьому пристрої. Подорож не змінилася, натомість можна завантажити файл.",
  "Offline copy removed from this device.": "Офлайн-копію видалено з цього пристрою.",
  "Could not remove the offline copy. Try again before you share this device.":
    "Не вдалося видалити офлайн-копію. Спробуйте ще раз, перш ніж давати комусь цей пристрій.",
  "Saved trip": "Збережена подорож",
  "This browser cannot keep an offline copy. Download a file instead.":
    "Цей браузер не може тримати офлайн-копію. Завантажте натомість файл.",
  "Checking this device…": "Перевіряємо цей пристрій…",
  "Offline app storage could not start. Use the portable HTML pack instead.":
    "Офлайн-сховище не запустилося. Скористайтеся натомість HTML-файлом.",
  "No country context": "Країну не вибрано",
  "Change source country or currency. Current source: {country}, {currency} {code}.":
    "Змінити країну чи валюту, звідки гроші. Зараз: {country}, {currency} {code}.",
  "Change destination country or currency. Current destination: {country}, {currency} {code}.":
    "Змінити країну чи валюту, куди їдете. Зараз: {country}, {currency} {code}.",
  "Reading the price…": "Читаємо ціну…",
  "{quote} per {base}: {value}": "{quote} за 1 {base}: {value}",
  "Visual chart ready. The selected exact observation is not represented by this aggregated series; use the table and summary for exact semantics.":
    "Графік готовий. Вибраного дня на ньому немає, бо він показує узагальнені дані. Точні значення є в таблиці й підсумку.",
  "Visual chart ready. The selected historical observation is marked on the line; the table contains the same series data.":
    "Графік готовий. Вибраний день позначено на лінії, ті самі дані є в таблиці.",
  "Visual chart is unavailable. The historical summary and data table remain available.":
    "Графік недоступний. Підсумок і таблиця з даними працюють.",
  "Link copied.": "Посилання скопійовано.",
  "Copy failed. Select the link below and copy it yourself.":
    "Не вдалося скопіювати. Виділіть посилання нижче й скопіюйте самі.",
  "Copy failed. Open the page and copy its address instead.":
    "Не вдалося скопіювати. Відкрийте сторінку й скопіюйте її адресу.",
  "This link cannot be copied here.": "Тут це посилання не можна скопіювати.",
  "Cultural Currency": "Cultural Currency",
  "Sharing did not work here. Copy the link instead.":
    "Поділитися звідси не вдалося. Скопіюйте натомість посилання.",
  "Barcode captured. Review the digits, then select Look up product.":
    "Штрихкод зчитано. Перевірте цифри й натисніть «Знайти товар».",
  "Requesting camera permission…": "Просимо дозвіл на камеру…",
  "Point the camera at a barcode. You can stop at any time.":
    "Наведіть камеру на штрихкод. Зупинити можна будь-коли.",
  "Camera unavailable or permission denied. Enter the code manually.":
    "Камера недоступна або доступ заборонено. Введіть код вручну.",
  "Camera stopped. You can enter a barcode manually.":
    "Камеру зупинено. Штрихкод можна ввести вручну.",
  "from {date}": "з {date}",
  "{count} travellers": ["{count} мандрівник", "{count} мандрівники", "{count} мандрівників"],
  "{count} days": ["{count} день", "{count} дні", "{count} днів"],
  "Remove this draft from this browser?": "Видалити цю чернетку з браузера?",
  "The draft could not be removed.": "Не вдалося видалити чернетку.",
  "Your old drafts could not be read": "Ваші старі чернетки не вдалося прочитати",
  "This browser does not allow passing the draft on. Open Plan and enter it there.":
    "Цей браузер не дозволяє передати чернетку. Відкрийте «План» і введіть дані там.",
  "This draft could not be filled in. Choose the currency and destination here; the draft is unchanged.":
    "Не вдалося заповнити з чернетки. Виберіть валюту й напрямок тут, чернетка не змінилася.",
  "Filled in from your draft. Check the details, then continue.":
    "Заповнено з вашої чернетки. Перевірте дані й продовжуйте.",
  "Forgotten. This page still shows the day you opened.":
    "Забуто. На сторінці досі той день, який ви відкрили.",
  "This browser did not let us forget the day.": "Браузер не дозволив нам забути цей день.",
  "The microphone is blocked in this browser. You can type instead.":
    "Мікрофон у цьому браузері заблоковано. Можна написати.",
  "Speech is turned off in this browser. You can type instead.":
    "Розпізнавання мовлення в цьому браузері вимкнено. Можна написати.",
  "Nothing was heard. Try again or type it.": "Нічого не чути. Спробуйте ще раз або напишіть.",
  "No microphone was found. You can type instead.": "Мікрофона не знайдено. Можна написати.",
  "Speech needs a connection. You can type instead.":
    "Для розпізнавання потрібен зв’язок. Можна написати.",
  "Stopped listening.": "Більше не слухаємо.",
  "Check the text, then press Go.": "Перевірте текст і натисніть кнопку.",
  "That did not work. Type it.": "Не вийшло. Напишіть.",
  "Nothing was heard.": "Нічого не чути.",
  "Listening… Your browser may use its own online speech service.":
    "Слухаємо… Браузер може користуватися власним онлайн-сервісом розпізнавання.",
  "The microphone could not start. You can type instead.":
    "Мікрофон не запустився. Можна написати.",
};
