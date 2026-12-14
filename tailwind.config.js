// Configuración para COMPILAR Tailwind (en vez de usar el CDN, que arma los estilos en el
// celular del cliente en cada página y la vuelve lenta). Usa el mismo tema que
// frontend/static/frontend/js/tailwind-config.js, que sigue siendo la única fuente del tema.
//
// Después de cambiar clases en plantillas o JS, regenerar el CSS con:
//   npx tailwindcss@3.4.17 -c tailwind.config.js -i frontend/tailwind.entrada.css -o frontend/static/frontend/css/tailwind.css --minify
global.tailwind = {};
require("./frontend/static/frontend/js/tailwind-config.js");

module.exports = {
  ...global.tailwind.config,
  content: [
    "./frontend/templates/**/*.html",
    "./frontend/static/frontend/js/**/*.js",
    "./pagos/templates/**/*.html",
    "./frontend/views.py",
  ],
};
