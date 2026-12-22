
(() => {
    const $ = id => document.getElementById(id);

    let rooms = [];

    const dialog = $('roomDialog');

    const csrf = document.querySelector(
        'meta[name="room-csrf"]'
    ).content;

    function escapeHtml(value) {
        return String(value ?? '').replace(
            /[&<>"']/g,
            c => ({
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                '"': '&quot;',
                "'": '&#39;'
            })[c]
        );
    }

    async function api(url, method = 'GET', data) {
        const options = {
            method,
            credentials: 'same-origin',
            cache: 'no-store',
            headers: {
                'Content-Type': 'application/json',
                'X-Room-CSRF': csrf
            }
        };

        if (data !== undefined) {
            options.body = JSON.stringify(data);
        }

        const response = await fetch(url, options);

        if (response.redirected) {
            throw new Error(
                'Phiên đăng nhập đã hết hạn.'
            );
        }

        const type = response.headers.get(
            'content-type'
        ) || '';

        if (!type.includes('application/json')) {
            throw new Error(
                `Lỗi máy chủ HTTP ${response.status}`
            );
        }

        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error(
                result.message || 'Thao tác thất bại.'
            );
        }

        return result;
    }

    function render() {
        $('totalRooms').textContent = rooms.length;

        $('activeRooms').textContent =
            rooms.filter(r => r.active).length;

        $('inactiveRooms').textContent =
            rooms.filter(r => !r.active).length;

        $('emptyRooms').textContent =
            rooms.filter(r => r.doctor_count === 0).length;

        const keyword = $('roomSearch').value
            .trim().toLowerCase();

        const status = $('roomFilter').value;

        const filtered = rooms.filter(r => {
            const text = [
                r.code, r.name, r.location
            ].join(' ').toLowerCase();

            return text.includes(keyword) &&
                (
                    status === 'all' ||
                    (status === 'active' && r.active) ||
                    (status === 'inactive' && !r.active)
                );
        });

        $('roomRows').innerHTML = filtered.map(r => `
            <tr>
                <td><strong>${escapeHtml(r.code)}</strong></td>
                <td>${escapeHtml(r.name)}</td>
                <td>${escapeHtml(r.location || '—')}</td>
                <td>${Number(r.doctor_count)} bác sĩ</td>
                <td>
                    <span class="room-status ${
                        r.active
                            ? 'room-active'
                            : 'room-inactive'
                    }">
                        ${r.active
                            ? 'Đang hoạt động'
                            : 'Ngừng hoạt động'}
                    </span>
                </td>
                <td>
                    <button class="room-btn"
                            data-edit="${Number(r.id)}">
                        Sửa
                    </button>
                    <button class="room-btn room-danger"
                            data-delete="${Number(r.id)}"
                            ${r.doctor_count > 0 ? 'disabled' : ''}>
                        Xóa
                    </button>
                </td>
            </tr>
        `).join('') || `
            <tr>
                <td colspan="6"
                    style="text-align:center;padding:30px">
                    Không tìm thấy phòng khám.
                </td>
            </tr>
        `;
    }

    async function loadRooms() {
        const result = await api('/api/rooms');
        rooms = result.data;
        render();
    }

    function openRoom(room = null) {
        $('roomForm').reset();
        $('roomFormError').textContent = '';

        $('roomDialogTitle').textContent = room
            ? 'Cập nhật phòng khám'
            : 'Thêm phòng khám';

        $('roomId').value = room?.id || '';
        $('roomCode').value = room?.code || '';
        $('roomName').value = room?.name || '';
        $('roomLocation').value = room?.location || '';
        $('roomDescription').value =
            room?.description || '';

        $('roomActive').value = String(
            room?.active ?? true
        );

        dialog.showModal();
    }

    $('addRoom').addEventListener(
        'click', () => openRoom()
    );

    $('closeRoom').addEventListener(
        'click', () => dialog.close()
    );

    $('cancelRoom').addEventListener(
        'click', () => dialog.close()
    );

    $('roomSearch').addEventListener('input', render);
    $('roomFilter').addEventListener('change', render);

    $('roomForm').addEventListener('submit', async e => {
        e.preventDefault();

        const id = $('roomId').value;

        const data = {
            code: $('roomCode').value.trim(),
            name: $('roomName').value.trim(),
            location: $('roomLocation').value.trim(),
            description: $('roomDescription').value.trim(),
            active: $('roomActive').value === 'true'
        };

        $('saveRoom').disabled = true;
        $('roomFormError').textContent = '';

        try {
            const result = await api(
                id ? `/api/rooms/${id}` : '/api/rooms',
                id ? 'PUT' : 'POST',
                data
            );

            dialog.close();

            $('roomMessage').textContent =
                result.message;

            await loadRooms();

        } catch (error) {
            const target = dialog.open
                ? $('roomFormError')
                : $('roomMessage');

            target.textContent = error.message;

        } finally {
            $('saveRoom').disabled = false;
        }
    });

    $('roomRows').addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit]');
        const remove = e.target.closest('[data-delete]');

        if (edit) {
            const room = rooms.find(
                r => r.id === Number(edit.dataset.edit)
            );

            if (room) openRoom(room);
        }

        if (remove) {
            const room = rooms.find(
                r => r.id === Number(remove.dataset.delete)
            );

            if (!room || room.doctor_count > 0) return;

            if (!confirm(`Xóa ${room.name}?`)) return;

            remove.disabled = true;

            try {
                const result = await api(
                    `/api/rooms/${room.id}`,
                    'DELETE'
                );

                $('roomMessage').textContent =
                    result.message;

                await loadRooms();

            } catch (error) {
                $('roomMessage').textContent =
                    error.message;

                remove.disabled = false;
            }
        }
    });

    loadRooms().catch(error => {
        $('roomMessage').textContent = error.message;
    });
})();
