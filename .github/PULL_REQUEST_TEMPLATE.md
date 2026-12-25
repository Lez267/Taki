## Resumen

Describe brevemente qué cambia este Pull Request y por qué.

## Tipo de cambio

- [ ] Corrección de error (bug fix)
- [ ] Nueva función o mejora
- [ ] Mejora visual / diseño / accesibilidad
- [ ] Documentación o empaquetado

## Comprobaciones

- [ ] `python -B -m unittest discover -s tests -p "test_*.py"` pasa en verde
- [ ] `node --test tests/test_letras_kinetic.mjs tests/test_text_transition.mjs` pasa en verde
- [ ] `node tests/test_lyrics_race.cjs` pasa en verde
- [ ] Sin claves API, archivos `.env`, `datos/` ni modelos `.onnx`/`.bin` incluidos
- [ ] Si se añadió un archivo nuevo en `assets/`, se actualizó `PUBLIC_ASSETS` en `tools/build_windows.py`
