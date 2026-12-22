
'use strict';

window.PatientAuth = (() => {

    const ACCOUNT_KEYS = [
        'medicareLoggedIn',
        'medicareUser',
        'medicareLogin',
        'medicareUserInfo',
        'medicarePatient',
        'currentUser',
        'user',
        'medicareLatestBooking',
        'medicareProfile'
    ];

    // Xóa dữ liệu tài khoản cũ trên trình duyệt
    function clear() {
        ACCOUNT_KEYS.forEach(key => {
            localStorage.removeItem(key);
        });
    }

    // Đồng bộ thông tin từ backend
    function save(user) {
        localStorage.setItem(
            'medicareLoggedIn', 'true'
        );

        localStorage.setItem(
            'medicareUser', JSON.stringify(user)
        );

        localStorage.setItem(
            'medicareLogin', JSON.stringify(user)
        );
    }

    // Kiểm tra phiên đăng nhập thực tế
    async function check() {
        const response = await fetch('/api/auth/me', {
            method: 'GET',
            credentials: 'include',
            cache: 'no-store'
        });

        if (response.status === 401 ||
            response.status === 403) {
            clear();
            return null;
        }

        if (!response.ok) {
            throw new Error(
                'Không thể kiểm tra phiên đăng nhập.'
            );
        }

        const data = await response.json();

        if (!data.success || !data.user) {
            throw new Error(
                'Thông tin xác thực không hợp lệ.'
            );
        }

        save(data.user);
        return data.user;
    }

    // Chuyển về trang đăng nhập
    function requireLogin() {
        clear();
        window.location.replace('dang-nhap.html');
    }

    // Kiểm tra trang yêu cầu đăng nhập
    async function requireUser() {
        const user = await check();

        if (!user) {
            requireLogin();
            return null;
        }

        return user;
    }

    // Đăng xuất thực sự khỏi backend
    async function logout() {
        const response = await fetch('/api/auth/logout', {
            method: 'POST',
            credentials: 'include',
            cache: 'no-store'
        });

        // Session đã hết hiệu lực
        if (response.status === 401) {
            clear();
            window.location.replace('trang-chu.html');
            return;
        }

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(
                data.message || 'Đăng xuất thất bại.'
            );
        }

        clear();
        window.location.replace('trang-chu.html');
    }

    return {
        clear,
        save,
        check,
        requireLogin,
        requireUser,
        logout
    };

})();
