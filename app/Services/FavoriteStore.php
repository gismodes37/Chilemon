<?php
declare(strict_types=1);

namespace App\Services;

use PDO;

/**
 * Saves a user's favorite nodes.
 */
final class FavoriteStore
{
    public function __construct(private readonly PDO $db)
    {
    }

    /**
     * Creates or updates a favorite. When $originalNode differs from $node, the
     * existing favorite is renamed instead of creating a second one.
     *
     * @return bool false when the new node id already belongs to another favorite
     */
    public function save(int $userId, string $node, string $alias, string $description, string $originalNode = ''): bool
    {
        $values = [
            ':uid' => $userId,
            ':node' => $node,
            ':alias' => ($alias === '' ? null : $alias),
            ':desc' => ($description === '' ? null : $description),
        ];

        if ($originalNode !== '' && $originalNode !== $node) {
            $taken = $this->db->prepare('SELECT 1 FROM favorites WHERE user_id = :uid AND node_id = :node');
            $taken->execute([':uid' => $userId, ':node' => $node]);
            if ($taken->fetchColumn() !== false) {
                return false;
            }

            $rename = $this->db->prepare('
                UPDATE favorites SET node_id = :node, alias = :alias, description = :desc
                WHERE user_id = :uid AND node_id = :original
            ');
            $rename->execute($values + [':original' => $originalNode]);
            if ($rename->rowCount() > 0) {
                return true;
            }
            // The original was deleted meanwhile: save it as a new favorite.
        }

        $this->db->prepare('
            INSERT INTO favorites (user_id, node_id, alias, description)
            VALUES (:uid, :node, :alias, :desc)
            ON CONFLICT(user_id, node_id) DO UPDATE SET
                alias = excluded.alias,
                description = excluded.description
        ')->execute($values);

        return true;
    }
}
