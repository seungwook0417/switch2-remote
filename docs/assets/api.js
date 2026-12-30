// Shows page.json with Swagger UI. openapi.json is the file for other tools. The site has no server behind it, so there is no "Try it out" and nothing is sent to a validator.
const dark = matchMedia('(prefers-color-scheme: dark)');
const sync = () => document.documentElement.classList.toggle('dark-mode', dark.matches);
sync();
dark.addEventListener('change', sync);
const target = document.getElementById(location.hash.slice(1)); // #example: Swagger UI would take it for its own link, and pushes it down while drawing
SwaggerUIBundle({
  url: 'page.json', dom_id: '#swagger-ui', supportedSubmitMethods: [], validatorUrl: null, defaultModelsExpandDepth: 0,
  deepLinking: !target, onComplete: () => target?.scrollIntoView(),
});
