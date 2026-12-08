<?php

namespace Database\Seeders;

use App\Models\User;
use Illuminate\Database\Console\Seeds\WithoutModelEvents;
use Illuminate\Database\Seeder;

class DatabaseSeeder extends Seeder
{
    use WithoutModelEvents;

    /**
     * Seed the application's database.
     */
    public function run(): void
    {
        // User::factory(10)->create();

        // Só para desenvolvimento local (senha "password", da UserFactory). Em cliente, use php artisan painel:usuario.
        User::factory()->dono()->create([
            'name' => 'Test User',
            'email' => 'test@example.com',
        ]);
    }
}
