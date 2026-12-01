<?php
declare(strict_types=1);

/**
 * bin/reset-password.php
 * -----------------------------------------------
 * Restablece la contraseña de un usuario existente.
 *
 * Uso:
 *   sudo -u www-data php bin/reset-password.php
 * -----------------------------------------------

 */

echo "\n🔐 ChileMon - Reset Password\n";
echo "----------------------------------\n";

$dbPath = dirname(__DIR__) . '/data/chilemon.sqlite';

if (!file_exists($dbPath)) {
    echo "❌ Base de datos no encontrada.\n";
    echo "   Ruta esperada: {$dbPath}\n";
    exit(1);
}

/**
 * En Linux/macOS ocultamos la entrada con stty. En Windows o sin terminal
 * (pipe/CI) stty no existe y su error ensucia la salida, así que se omite.
 */
function readHidden(string $label): string
{
    echo $label;

    $isTty = function_exists('stream_isatty') && stream_isatty(STDIN);
    $canStty = PHP_OS_FAMILY !== 'Windows';

    if ($isTty && $canStty) {
        @system('stty -echo 2>/dev/null', $code);
        $value = trim((string) fgets(STDIN));
        if (($code ?? 1) === 0) {
            @system('stty echo 2>/dev/null');
        }
        echo "\n";
        return $value;
    }

    return trim((string) fgets(STDIN));
}

try {
    $pdo = new PDO('sqlite:' . $dbPath);
    $pdo->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);

    $username = trim((string) fgets(STDIN) ?: '');

    if ($username === '') {
        echo "❌ Debe indicar un usuario\n";
        exit(1);
    }

    $stmt = $pdo->prepare("SELECT id FROM users WHERE username = ?");
    $stmt->execute([$username]);

    if (!$stmt->fetch()) {
        echo "❌ Usuario no encontrado: {$username}\n";
        echo "   Créeo con: sudo -u www-data php bin/create-user.php\n";
        exit(1);
    }

    $password = readHidden("Nueva contraseña (mínimo 8 caracteres): ");

    if (strlen($password) < 8) {
        echo "❌ Contraseña muy corta (mínimo 8 caracteres)\n";
        exit(1);
    }

    $confirm = readHidden("Confirmar contraseña: ");
    if ($password !== $confirm) {
        echo "❌ Las contraseñas no coinciden\n";
        exit(1);
    }

    $hash = password_hash($password, PASSWORD_DEFAULT);
    if ($hash === false) {
        echo "❌ No se pudo generar el hash de la contraseña\n";
        exit(1);
    }

    // La columna es password_hash (install/sql/schema.sql), no "password".
    $update = $pdo->prepare("UPDATE users SET password_hash = ? WHERE username = ?");
    $update->execute([$hash, $username]);

    if ($update->rowCount() === 0) {
        echo "⚠️  El usuario ya usa esa contraseña. No se modificó nada.\n";
        exit(0);
    }

    echo "✅ Contraseña actualizada para: {$username}\n";
    echo "   Inicie sesión en el dashboard con su usuario y la contraseña nueva.\n";

} catch (Throwable $e) {
    echo "❌ Error: " . $e->getMessage() . "\n";
    exit(1);
}