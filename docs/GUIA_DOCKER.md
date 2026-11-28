# 🐳 Guía Rápida: Entorno Local (Docker)

Esta guía contiene los comandos esenciales para levantar, apagar y administrar tu entorno de desarrollo de ChileMon utilizando Docker Compose.

Todos los comandos deben ejecutarse desde la raíz del proyecto (`c:\www\chilemon` o equivalente).

---

## 1. Comandos de Ciclo de Vida (Subir y Bajar)

### Levantar el entorno
Arranca los contenedores en segundo plano (`-d`) construyendo la imagen si es necesario (`--build`).
```bash
docker-compose up -d --build
```
> **Nota:** Puedes omitir `--build` si ya construiste la imagen y solo quieres arrancar. (Ej: `docker-compose up -d`)

### Apagar el entorno
Detiene los contenedores y los elimina (no borra los datos de la base de datos).
```bash
docker-compose down
```

### Reiniciar el entorno
Útil si cambiaste configuraciones globales.
```bash
docker-compose restart
```

---

## 2. Primer Acceso

Al arrancar, el contenedor aplica el schema SQLite y crea el usuario administrador automáticamente (solo si la base no tiene usuarios).

- URL: http://localhost:8090
- Usuario: `admin`
- Contraseña: `admin1234`

> **Solo para desarrollo:** Asterisk está simulado (`docker/asterisk-mock.sh`) y las credenciales de `docker-compose.yml` son valores de prueba. No uses esta configuración en un nodo real.

> **Acceso solo local:** el puerto se publica en `127.0.0.1:8090`, por lo que el panel no es accesible desde otras máquinas de la red. Si necesitas abrirlo (por ejemplo, Docker en una VM remota), cambia el mapeo a `"8090:80"` en `docker-compose.yml` y cambia antes la contraseña del admin.

**Crear usuarios adicionales (opcional):**
```bash
docker-compose exec chilemon php bin/create-user.php
```

---

## 3. Comandos Útiles de Monitoreo

### Ver los Logs del sistema (Apache/PHP)
Para ver qué está pasando por debajo o depurar errores de PHP en tiempo real:
```bash
docker-compose logs -f
```
*(Presiona `Ctrl + C` para salir de los logs)*

### Entrar al contenedor (Consola)
Si necesitas revisar archivos por dentro o ejecutar comandos manuales en el entorno simulado:
```bash
docker-compose exec chilemon bash
```
*(Escribe `exit` para salir de la consola del contenedor)*

---

## 4. Resetear el Entorno (Peligro)

Si algo se rompe y quieres empezar de cero (borra todo: la base de datos, los logs y los respaldos guardados en los volúmenes `chilemon_data`, `chilemon_logs` y `chilemon_backups`):
```bash
docker-compose down -v
rm -f data/chilemon.sqlite
```
Luego vuelve a levantar el entorno; la base de datos se inicializa sola.
