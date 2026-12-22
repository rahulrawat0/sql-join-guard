-- Fixed: the orders filter lives in ON, so users with no paid
-- orders still appear (with NULL total).
SELECT u.name, o.total
FROM users u
LEFT JOIN orders o ON o.user_id = u.id AND o.status = 'paid';
