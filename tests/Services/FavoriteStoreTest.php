<?php
declare(strict_types=1);

namespace Tests\Services;

use App\Services\FavoriteStore;
use PDO;
use PHPUnit\Framework\Attributes\CoversClass;
use PHPUnit\Framework\Attributes\Test;
use PHPUnit\Framework\TestCase;

#[CoversClass(FavoriteStore::class)]
final class FavoriteStoreTest extends TestCase
{
    private PDO $db;
    private FavoriteStore $store;

    protected function setUp(): void
    {
        $this->db = new PDO('sqlite::memory:');
        $this->db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
        $this->db->exec('CREATE TABLE favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, node_id TEXT NOT NULL,
            alias TEXT, description TEXT, UNIQUE(user_id, node_id))');
        $this->store = new FavoriteStore($this->db);
        $this->store->save(1, '9999', 'Echo', 'Test');
        $this->store->save(2, '9999', 'Other user', '');
    }

    /** @return list<string> */
    private function rows(): array
    {
        return $this->db->query(
            "SELECT id || '|' || user_id || '|' || node_id || '|' || COALESCE(alias, '-') || '|' || COALESCE(description, '-')
             FROM favorites ORDER BY id"
        )->fetchAll(PDO::FETCH_COLUMN);
    }

    #[Test]
    public function saving_without_original_keeps_the_upsert(): void
    {
        self::assertTrue($this->store->save(1, '9999', 'New', ''));
        self::assertSame(['1|1|9999|New|-', '2|2|9999|Other user|-'], $this->rows());
    }

    #[Test]
    public function changing_the_node_id_renames_only_that_users_row(): void
    {
        self::assertTrue($this->store->save(1, '3009999', 'Echo 2', 'D', '9999'));
        self::assertSame(['1|1|3009999|Echo 2|D', '2|2|9999|Other user|-'], $this->rows());
    }

    #[Test]
    public function renaming_onto_another_favorite_is_refused_and_changes_nothing(): void
    {
        $this->store->save(1, '3009999', 'Taken', '');
        $before = $this->rows();

        self::assertFalse($this->store->save(1, '3009999', 'X', 'Y', '9999'));
        self::assertSame($before, $this->rows());
    }
}
