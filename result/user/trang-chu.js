
'use strict';

document.addEventListener('DOMContentLoaded', async function () {

    // ==========================================
    // 1. CẤU HÌNH
    // ==========================================

    const HOME_URL = 'trang-chu.html';
    const REGISTER_URL = 'dang-ky.html';
    const LOGIN_URL = 'dang-nhap.html';
    const BOOKING_URL = 'dat-lich.html';
    const DOCTOR_URL = 'bac-si.html';

    const ACCOUNT_KEYS = [
        'medicareUser',
        'medicareLogin',
        'medicareUserInfo',
        'medicarePatient',
        'currentUser',
        'user'
    ];

    const authButtons =
        document.querySelector('.auth-buttons');

    const navigation =
        document.querySelector('.mc-nav');

    // ==========================================
    // 2. KIỂM TRA ĐĂNG NHẬP
    // ==========================================
let verifiedUser = null;

function isLoggedIn() {
    return verifiedUser !== null;
}

function getPatientAccount() {
    if (!verifiedUser) return null;

    return {
        name: String(
            verifiedUser.fullname ||
            verifiedUser.full_name ||
            verifiedUser.fullName ||
            verifiedUser.hoTen ||
            verifiedUser.name ||
            'Bệnh nhân'
        ).trim() || 'Bệnh nhân',

        phone: verifiedUser.phone || ''
    };
}

    // ==========================================
    // 3. HÀM HỖ TRỢ
    // ==========================================

    function escapeHTML(value) {

        const element =
            document.createElement('span');

        element.textContent = String(value);

        return element.innerHTML;
    }

    function getInitials(name) {

        const words = name.trim().split(/\s+/);

        if (words.length === 1) {
            return words[0]
                .substring(0, 2)
                .toUpperCase();
        }

        return (
            words[0].charAt(0) +
            words[words.length - 1].charAt(0)
        ).toUpperCase();
    }

    function goToProtectedPage(url) {

        if (!isLoggedIn()) {
            window.location.href = REGISTER_URL;
            return;
        }

        window.location.href = url;
    }

    // ==========================================
    // 4. HIỂN THỊ MENU THEO ĐĂNG NHẬP
    // ==========================================


function renderNavigation() {

    if (!navigation) {
        return;
    }

    if (!isLoggedIn()) {
        // Chưa đăng nhập: Ẩn toàn bộ menu.
        navigation.style.display = 'none';
        return;
    }

    // Đã đăng nhập: Hiển thị menu đầy đủ.
    navigation.innerHTML = `
        <a href="${HOME_URL}" class="active">
            Trang chủ
        </a>

        <a href="${BOOKING_URL}">
            Đặt lịch khám
        </a>

        <a href="${DOCTOR_URL}">
            Bác sĩ
        </a>

        <a href="lich-su-kham.html">
            Lịch hẹn của tôi
        </a>

        <a href="ho-so.html">
            Hồ sơ sức khỏe
        </a>
    `;

    navigation.style.removeProperty('display');
}


    // ==========================================
    // 5. HIỂN THỊ TÀI KHOẢN
    // ==========================================

    function renderAccount() {

        if (!authButtons) {
            return;
        }

        if (!isLoggedIn()) {

            authButtons.innerHTML = `
                <a href="${LOGIN_URL}"
                   class="login-btn">
                    Đăng nhập
                </a>

                <a href="${REGISTER_URL}"
                   class="register-btn">
                    Đăng ký
                </a>
            `;

            return;
        }

        const patient = getPatientAccount();

        const displayName = patient
            ? patient.name
            : 'Bệnh nhân';

        const initials = patient
            ? getInitials(patient.name)
            : 'BN';

        authButtons.innerHTML = `
            <div class="patient-account"
                 id="patientAccount">

                <button
                    type="button"
                    class="patient-account-toggle"
                    id="patientAccountToggle"
                    aria-expanded="false"
                    aria-controls="patientDropdown"
                >

                    <span class="patient-avatar">
                        ${escapeHTML(initials)}
                    </span>

                    <span class="patient-account-info">

                        <span class="patient-account-name">
                            ${escapeHTML(displayName)}
                        </span>

                    </span>

                </button>

                <div
                    class="patient-dropdown hidden"
                    id="patientDropdown"
                >

                    <a href="ho-so.html">
                        Thông tin hồ sơ
                    </a>

                    <a href="lich-su-kham.html">
                        Lịch sử khám bệnh
                    </a>

                    <button
                        type="button"
                        id="patientLogout">
                        Đăng xuất
                    </button>

                </div>

            </div>
        `;

        setupAccountDropdown();
    }

    // ==========================================
    // 6. MENU TÀI KHOẢN
    // ==========================================

    function setupAccountDropdown() {

        const toggle = document.getElementById(
            'patientAccountToggle'
        );

        const dropdown = document.getElementById(
            'patientDropdown'
        );

        const account = document.getElementById(
            'patientAccount'
        );

        const logoutButton = document.getElementById(
            'patientLogout'
        );

        if (!toggle || !dropdown) {
            return;
        }

        toggle.addEventListener('click', function () {

            const isOpen =
                !dropdown.classList.contains('hidden');

            dropdown.classList.toggle(
                'hidden',
                isOpen
            );

            toggle.setAttribute(
                'aria-expanded',
                String(!isOpen)
            );
        });

        document.addEventListener('click', function (event) {

            if (
                account &&
                !account.contains(event.target)
            ) {

                dropdown.classList.add('hidden');

                toggle.setAttribute(
                    'aria-expanded',
                    'false'
                );
            }
        });
        if (logoutButton) {
            logoutButton.addEventListener('click', async function () {
                if (!confirm('Bạn có chắc chắn muốn đăng xuất?')) {
                    return;
                }

            logoutButton.disabled = true;

            try {
                await PatientAuth.logout();
            } catch (error) {
                console.error('Lỗi đăng xuất:', error);
                alert('Không thể đăng xuất. Vui lòng thử lại.');
            } finally {
                logoutButton.disabled = false;
            }
        });
    }
}

    // ==========================================
    // 7. XỬ LÝ NÚT ĐẶT LỊCH / TÌM BÁC SĨ
    // ==========================================

    function setupProtectedLinks() {

        // Các liên kết tới chức năng cần đăng nhập.
        const protectedPages = [
            'dat-lich.html',
            'bac-si.html',
            'ho-so.html',
            'lich-su-kham.html'
        ];

        document.querySelectorAll('a[href]').forEach(
            function (link) {

                const href = link.getAttribute('href');

                if (!href) {
                    return;
                }

                const page = href
                    .split('?')[0]
                    .split('#')[0]
                    .split('/')
                    .pop()
                    .toLowerCase();

                if (!protectedPages.includes(page)) {
                    return;
                }

                link.addEventListener(
                    'click',
                    function (event) {

                        if (!isLoggedIn()) {

                            event.preventDefault();

                            window.location.href =
                                REGISTER_URL;
                        }
                    }
                );
            }
        );
    }

    // ==========================================
    // 8. XỬ LÝ CHỌN CHUYÊN KHOA
    // ==========================================

    function setupSpecialtyCards() {

        const cards = document.querySelectorAll(
            '.specialty-card'
        );

        cards.forEach(function (card) {

            card.style.cursor = 'pointer';

            card.addEventListener(
                'click',
                function (event) {

                    // Tránh xử lý hai lần nếu có link.
                    if (event.target.closest('a')) {
                        return;
                    }

                    if (!isLoggedIn()) {

                        // Chưa đăng nhập:
                        // Không chuyển sang trang đặt lịch.
                        window.location.href =
                            REGISTER_URL;

                        return;
                    }

                    const title = card.querySelector(
                        'h3, h2, .specialty-name'
                    );

                    if (title) {

                        localStorage.setItem(
                            'selectedSpecialty',
                            title.textContent.trim()
                        );
                    }

                    goToProtectedPage(BOOKING_URL);
                }
            );
        });
    }

    // ==========================================
    // 9. NÚT ĐẶT LỊCH KHÔNG CÓ LINK
    // ==========================================

    function setupBookingButtons() {

        const buttons = document.querySelectorAll(
            '.booking-btn, .doctor-btn'
        );

        buttons.forEach(function (button) {

            button.addEventListener(
                'click',
                function (event) {

                    // Link có href hợp lệ đã được
                    // xử lý tại setupProtectedLinks().
                    if (
                        button.tagName === 'A' &&
                        button.getAttribute('href') &&
                        button.getAttribute('href') !== '#'
                    ) {
                        return;
                    }

                    event.preventDefault();

                    if (
                        button.classList.contains(
                            'doctor-btn'
                        )
                    ) {
                        goToProtectedPage(DOCTOR_URL);
                    } else {
                        goToProtectedPage(BOOKING_URL);
                    }
                }
            );
        });
    }

    // ==========================================
    // 10. KHỞI TẠO
    // ==========================================

try {
    verifiedUser = await PatientAuth.check();
} catch (error) {
    console.error('Lỗi kiểm tra đăng nhập:', error);
    verifiedUser = null;
}

renderNavigation();
renderAccount();
setupProtectedLinks();
setupSpecialtyCards();
setupBookingButtons();

});
