-- The classic silent bug: this LEFT JOIN behaves like an INNER JOIN.
SELECT u.name, o.total
FROM users u
LEFT JOIN orders o ON o.user_id = u.id
WHERE o.status = 'paid';
