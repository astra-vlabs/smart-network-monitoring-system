<?php
/**
 * Authentication functions
 */

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/db.php';

// Start session
if (session_status() === PHP_SESSION_NONE) {
    session_name(SESSION_NAME);
    session_start();
}

/**
 * Check if user is logged in
 */
function isLoggedIn(): bool {
    return isset($_SESSION['user_id']) && isset($_SESSION['username']);
}

/**
 * Require authentication - redirect to login if not authenticated
 */
function requireAuth(): void {
    if (!isLoggedIn()) {
        header('Location: login.php');
        exit;
    }
}

/**
 * Get current user info
 */
function getCurrentUser(): ?array {
    if (!isLoggedIn()) return null;
    return [
        'id' => $_SESSION['user_id'],
        'username' => $_SESSION['username'],
        'role' => $_SESSION['role'] ?? 'viewer'
    ];
}

/**
 * Attempt to log in user
 */
function login(string $username, string $password): bool {
    $user = dbQueryOne("SELECT * FROM users WHERE username = ?", [$username]);

    if (!$user) {
        return false;
    }

    if (!password_verify($password, $user['password_hash'])) {
        return false;
    }

    // Set session
    $_SESSION['user_id'] = $user['id'];
    $_SESSION['username'] = $user['username'];
    $_SESSION['role'] = $user['role'];

    // Update last login
    dbExecute("UPDATE users SET last_login = NOW() WHERE id = ?", [$user['id']]);

    return true;
}

/**
 * Log out user
 */
function logout(): void {
    $_SESSION = [];

    if (ini_get('session.use_cookies')) {
        $params = session_get_cookie_params();
        setcookie(
            session_name(),
            '',
            time() - 42000,
            $params['path'],
            $params['domain'],
            $params['secure'],
            $params['httponly']
        );
    }

    session_destroy();
}

/**
 * Check if user has required role
 */
function hasRole(string $requiredRole): bool {
    $user = getCurrentUser();
    if (!$user) return false;

    $roles = ['viewer' => 1, 'operator' => 2, 'admin' => 3];
    $userLevel = $roles[$user['role']] ?? 0;
    $requiredLevel = $roles[$requiredRole] ?? 0;

    return $userLevel >= $requiredLevel;
}

/**
 * CSRF token generation
 */
function generateCSRFToken(): string {
    if (empty($_SESSION['csrf_token'])) {
        $_SESSION['csrf_token'] = bin2hex(random_bytes(32));
    }
    return $_SESSION['csrf_token'];
}

/**
 * Validate CSRF token
 */
function validateCSRFToken(string $token): bool {
    return isset($_SESSION['csrf_token']) && hash_equals($_SESSION['csrf_token'], $token);
}
