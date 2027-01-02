<?php
declare(strict_types=1);

namespace App\Companion;

/**
 * Reads the Windows start/stop scripts that the dashboard offers for download.
 *
 * Only the files in FILES can be read: the name comes from the request.
 */
final class CompanionScripts
{
    public const FILES = ['start-companion.bat', 'stop-companion.bat'];

    public function __construct(private readonly string $directory)
    {
    }

    /**
     * @return string|null the script, or null when the file is not offered
     * @throws \RuntimeException when an offered script cannot be read
     */
    public function read(string $file): ?string
    {
        if (!in_array($file, self::FILES, true)) {
            return null;
        }

        $script = @file_get_contents($this->directory . '/' . $file);
        if ($script === false) {
            throw new \RuntimeException('Companion script could not be read: ' . $file);
        }

        // Windows cmd needs CRLF for labels/goto; the scripts are LF in git.
        return str_replace(["\r\n", "\n"], ["\n", "\r\n"], $script);
    }
}
