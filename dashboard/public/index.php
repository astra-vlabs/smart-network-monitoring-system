<?php
/**
 * Index page - Redirects to overview or login
 */

require_once __DIR__ . '/../includes/auth.php';

if (isLoggedIn()) {
    header('Location: overview.php');
} else {
    header('Location: login.php');
}
exit;
