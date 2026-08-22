# React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

While this project uses React, Vite supports many popular JS frameworks. [See all the supported frameworks](https://vitejs.dev/guide/#scaffolding-your-first-vite-project).

## Deploy Your Own

Deploy your own Vite project with Vercel.

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https://github.com/vercel/vercel/tree/main/examples/vite-react&template=vite-react)

_Live Example: https://vite-react-example.vercel.app_

### Deploying From Your Terminal

You can deploy your new Vite project with a single command from your terminal using [Vercel CLI](https://vercel.com/download):

```shell
$ vercel
```

## Outlier Scan Pro (`public/outlier-scan.html`)

Автономна HTML-сторінка (без збірки) для розвідки YouTube-конкурентів на YouTube Data API v3.
Відкривається як `http://localhost:5173/outlier-scan.html` під час `npm run dev` або просто через локальний
статичний сервер. API-ключ живе тільки в `localStorage` браузера.

Що вміє:

- **Аналіз до 6 каналів за раз** — медіана переглядів і коефіцієнт аномальності по кожному відео.
- **Окремі базові лінії для Shorts і довгих відео** — інакше Shorts перекошують медіану.
- **Свіжі відео (< 7 днів) не впливають на медіану** — вони ще не набрали свій показ.
- **«Вірусні зараз»** — швидкість (перегляди/день) проти медіанної швидкості каналу, а не сирі перегляди.
- **Патерни**: слова в назвах, що тягнуть угору й униз; формат назви (питання, числа, капс, емодзі);
  залежність від хронометражу; теплокарта «день тижня × година публікації»; лог-графік переглядів у часі.
- **Порівняння каналів**: перегляди на підписника, частка аномалій, темп заливок, залученість, частка Shorts, динаміка.
- **Пошук вірусних відео за нішею** — свіжі відео за ключовим словом, ранжовані за «перегляди ÷ підписники»,
  з фільтром на максимальний розмір каналу (щоб бачити молоді канали, які вистрілили).
- **Обране (swipe file)** з експортом, історія каналів, лічильник витраченої квоти, експорт JSON/CSV.
