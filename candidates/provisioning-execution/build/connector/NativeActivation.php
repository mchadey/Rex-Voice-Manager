<?php
declare(strict_types=1);

/** Native activation core. Host adapters supply authenticated scope and effects.
 * No bootstrap, credentials, shell commands or database writes occur here. */
final class NativeActivation {
    private Closure $read;
    public function __construct(callable $read) { $this->read = Closure::fromCallable($read); }

    private static function uuid(mixed $value): string {
        if (!is_string($value) || !preg_match('/\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\z/i', $value)) {
            throw new InvalidArgumentException('Invalid object or tenant UUID');
        }
        return strtolower($value);
    }
    private function one(string $sql, array $parameters): array {
        $row = ($this->read)($sql, $parameters);
        if (!is_array($row) || !$row) { throw new RuntimeException('Native object unavailable in selected tenant'); }
        return $row;
    }
    private function route(array $object, string $domain, string $name): void {
        $id = self::uuid($object['dialplan_uuid'] ?? null);
        $route = $this->one('SELECT dialplan_context, dialplan_xml FROM v_dialplans WHERE domain_uuid = :domain AND dialplan_uuid = :id', ['domain' => $domain, 'id' => $id]);
        if (($route['dialplan_context'] ?? null) !== $name || empty($route['dialplan_xml'])) {
            throw new RuntimeException('Native tenant dialplan must be generated before activation');
        }
    }
    public function plan(array $request, array $allowedDomains): array {
        if (array_diff(array_keys($request), ['object', 'domain_uuid', 'object_uuid'])) { throw new InvalidArgumentException('Unsupported activation fields'); }
        $kind = $request['object'] ?? '';
        if (!in_array($kind, ['ivr_option', 'ring_group_destination'], true)) { throw new InvalidArgumentException('Native activation not implemented for this object'); }
        $domain = self::uuid($request['domain_uuid'] ?? null);
        $id = self::uuid($request['object_uuid'] ?? null);
        $tenant = $this->one('SELECT domain_name FROM v_domains WHERE domain_uuid = :domain', ['domain' => $domain]);
        $name = $tenant['domain_name'] ?? '';
        // Names become cache keys: disallow wildcard/path/command delimiters.
        if (!is_string($name) || strlen($name) > 253 || !preg_match('/\A[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+\z/i', $name) || !in_array(strtolower($name), array_map('strtolower', $allowedDomains), true)) {
            throw new RuntimeException('Tenant outside native connector scope');
        }
        $keys = ['dialplan:' . $name];
        if ($kind === 'ring_group_destination') {
            $member = $this->one('SELECT ring_group_uuid FROM v_ring_group_destinations WHERE domain_uuid = :domain AND ring_group_destination_uuid = :id', ['domain' => $domain, 'id' => $id]);
            $group = $this->one('SELECT dialplan_uuid, ring_group_context FROM v_ring_groups WHERE domain_uuid = :domain AND ring_group_uuid = :id', ['domain' => $domain, 'id' => self::uuid($member['ring_group_uuid'] ?? null)]);
            if (($group['ring_group_context'] ?? null) !== $name) { throw new RuntimeException('Shared or foreign ring-group context'); }
            $this->route($group, $domain, $name);
        } else {
            $option = $this->one('SELECT ivr_menu_uuid FROM v_ivr_menu_options WHERE domain_uuid = :domain AND ivr_menu_option_uuid = :id', ['domain' => $domain, 'id' => $id]);
            $menuId = self::uuid($option['ivr_menu_uuid'] ?? null);
            $seen = [];
            do {
                if (isset($seen[$menuId]) || count($seen) >= 64) { throw new RuntimeException('IVR parent cycle or excessive depth'); }
                $seen[$menuId] = true;
                $menu = $this->one('SELECT dialplan_uuid, ivr_menu_context, ivr_menu_parent_uuid FROM v_ivr_menus WHERE domain_uuid = :domain AND ivr_menu_uuid = :id', ['domain' => $domain, 'id' => $menuId]);
                if (($menu['ivr_menu_context'] ?? null) !== $name) { throw new RuntimeException('Shared or foreign IVR context'); }
                $this->route($menu, $domain, $name);
                $keys[] = 'configuration:ivr.conf:' . $menuId;
                $parent = $menu['ivr_menu_parent_uuid'] ?? null;
                $menuId = $parent === null || $parent === '' ? null : self::uuid($parent);
            } while ($menuId !== null);
        }
        return ['object' => $kind, 'domain_uuid' => $domain, 'object_uuid' => $id,
                'cache_keys' => $keys, 'requires_reloadxml' => $kind === 'ring_group_destination'];
    }
    public function activate(array $request, array $allowedDomains, callable $ready, callable $deleteCache, callable $reloadXml): array {
        // Resolve the entire chain before ANY runtime effect.
        $plan = $this->plan($request, $allowedDomains);
        if ($ready() !== true) { throw new RuntimeException('Native event socket unavailable'); }
        foreach ($plan['cache_keys'] as $key) {
            if ($deleteCache($key) !== true) { throw new RuntimeException('Cache invalidation unverified; inspect before retrying'); }
        }
        if ($plan['requires_reloadxml'] && $reloadXml() !== true) { throw new RuntimeException('XML reload unverified; inspect before retrying'); }
        return ['state' => 'runtime_refresh_completed', 'object' => $plan['object'],
                'domain_uuid' => $plan['domain_uuid'], 'object_uuid' => $plan['object_uuid'],
                'call_acceptance_verified' => false];
    }
}
