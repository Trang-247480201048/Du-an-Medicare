document.addEventListener('DOMContentLoaded', () => {

    // Trang lich hen dang su dung module thong bao rieng.
    // Tam thoi giu nguyen de khong xung dot su kien.
    if (document.getElementById('patientBell')) {
        return;
    }

    const oldBell = document.querySelector(
        'header .ph-notification, ' +
        'header .mb-bell, ' +
        'header .mc-bell'
    );

    if (!oldBell) return;

    let bell = oldBell;

    // Chuyen span thanh button, giu nguyen class giao dien.
    if (oldBell.tagName !== 'BUTTON') {
        bell = document.createElement('button');
        bell.className = oldBell.className;
        bell.innerHTML = oldBell.innerHTML;
        oldBell.replaceWith(bell);
    }

    bell.type = 'button';
    bell.title = 'Thông báo';
    bell.setAttribute('aria-label', 'Thông báo');
    bell.classList.add('mc-notification-bell');

    const count = document.createElement('span');

    count.className = 'mc-notification-count';
    count.hidden = true;

    bell.appendChild(count);

    const modal = document.createElement('div');

    modal.className = 'mc-notification-modal';
    modal.hidden = true;

    modal.innerHTML = `
        <section class="mc-notification-dialog"
                 role="dialog"
                 aria-modal="true"
                 aria-labelledby="mcNotificationTitle">

            <button type="button"
                    class="mc-notification-close"
                    aria-label="Đóng">×</button>

            <h2 id="mcNotificationTitle">
                Thông báo của tôi
            </h2>

            <p class="mc-notification-hint">
                Email giả lập nội bộ MediCare,
                không gửi ra Gmail.
            </p>

            <div class="mc-notification-list"
                 aria-live="polite"></div>

        </section>
    `;

    document.body.appendChild(modal);

    const list = modal.querySelector(
        '.mc-notification-list'
    );

    const closeButton = modal.querySelector(
        '.mc-notification-close'
    );

    let requestVersion = 0;

    async function api(path, options = {}) {

        const response = await fetch(path, {
            ...options,
            credentials: 'same-origin',
            cache: 'no-store'
        });

        if (response.status === 401 ||
            response.status === 403 ||
            response.redirected) {

            const error = new Error(
                'Vui lòng đăng nhập để xem thông báo.'
            );

            error.unauthorized = true;

            throw error;
        }

        const data = await response.json();

        if (!response.ok || data.success === false) {
            throw new Error(
                data.message || 'Không tải được thông báo.'
            );
        }

        return data;
    }

    function updateCount(value) {

        const unread = Number(value) || 0;

        count.textContent = unread > 99
            ? '99+'
            : String(unread);

        count.hidden = unread <= 0;
    }

    function renderMessages(data) {

        list.replaceChildren();

        const messages = Array.isArray(data.messages)
            ? data.messages
            : [];

        if (!messages.length) {
            const empty = document.createElement('p');

            empty.className = 'mc-notification-empty';
            empty.textContent = 'Chưa có thông báo.';

            list.appendChild(empty);
            return;
        }

        for (const message of messages) {

            const item = document.createElement('details');

            item.className = 'mc-notification-item';

            if (!message.read) {
                item.classList.add('is-unread');
            }

            const subject = document.createElement('summary');

            subject.textContent =
                message.subject || 'Thông báo MediCare';

            const info = document.createElement('small');

            const date = new Date(message.date);

            const dateText = Number.isNaN(date.getTime())
                ? ''
                : date.toLocaleString('vi-VN');

            info.textContent =
                `Đến: ${message.email || ''} · ${dateText}`;

            const body = document.createElement('p');

            body.textContent = message.body || '';

            item.append(subject, info, body);

            let marking = false;

            item.addEventListener('toggle', async () => {

                if (!item.open ||
                    marking ||
                    !item.classList.contains('is-unread')) {
                    return;
                }

                marking = true;

                try {

                    await api(
                        '/api/my-notifications/' +
                        Number(message.id) + '/read',
                        {
                            method: 'POST',
                            headers: {
                                'X-Cancel-CSRF': data.csrf
                            }
                        }
                    );

                    item.classList.remove('is-unread');

                    await loadMail(false);

                } catch (error) {
                    console.error(error);
                } finally {
                    marking = false;
                }
            });

            list.appendChild(item);
        }
    }

    async function loadMail(show = false) {

        const version = ++requestVersion;

        try {

            const data = await api(
                '/api/my-notifications'
            );

            if (version !== requestVersion) return;

            updateCount(data.unread);

            if (show) {
                renderMessages(data);
            }

        } catch (error) {

            if (version !== requestVersion) return;

            if (error.unauthorized) {
                updateCount(0);
                list.replaceChildren();
            }

            if (show || !modal.hidden) {
                list.textContent = error.message;
            }
        }
    }

    function closeModal() {
        modal.hidden = true;
        list.replaceChildren();
        bell.focus();
    }

    bell.addEventListener('click', () => {

        modal.hidden = false;

        list.textContent = 'Đang tải thông báo...';

        closeButton.focus();

        loadMail(true);
    });

    closeButton.addEventListener('click', closeModal);

    modal.addEventListener('click', event => {
        if (event.target === modal) {
            closeModal();
        }
    });

    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && !modal.hidden) {
            closeModal();
        }
    });

    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) {
            loadMail(!modal.hidden);
        }
    });

    window.addEventListener('pageshow', () => {
        loadMail(!modal.hidden);
    });

    // Cap nhat so thong bao moi sau moi 30 giay.
    setInterval(() => {
        if (!document.hidden && modal.hidden) {
            loadMail(false);
        }
    }, 30000);

    if (window.lucide) {
        window.lucide.createIcons();
    }

    loadMail(false);
});