
'use strict';

(() => {

    const $ = id => document.getElementById(id);

    let medicines = [];
    let specialties = [];
    let services = [];

    const esc = value => String(value ?? '').replace(
        /[&<>"']/g,
        c => ({
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#39;'
        }[c])
    );

    const norm = value => String(value || '')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
        .replace(/đ/g, 'd');

    const money = value =>
        Number(value).toLocaleString('vi-VN') + ' ₫';

    async function loadMedicines() {

        try {

            const response = await fetch(
                '/api/admin/medicines',
                {
                    credentials: 'same-origin',
                    cache: 'no-store'
                }
            );

            if (response.redirected) {
                throw Error('Vui lòng đăng nhập lại.');
            }

            const result = await response.json();

            if (!response.ok || !result.success) {
                throw Error(
                    result.message || 'Không thể tải dữ liệu.'
                );
            }

            medicines = result.data;
            specialties = result.specialties;
            services = result.services || [];

            $('totalMedicines').textContent =
                result.stats.total;

            $('activeMedicines').textContent =
                result.stats.active;

            $('inactiveMedicines').textContent =
                result.stats.inactive;

            $('unpricedMedicines').textContent =
                result.stats.unpriced;
            
            const previousSpecialty = $('specialtyFilter').value;

            $('specialtyFilter').innerHTML =
                '<option value="">Tất cả chuyên khoa</option>' +
                specialties.map(s => `
                    <option value="${s.id}">
                        ${esc(s.name)}
                    </option>
                `).join('');
            $('specialtyFilter').value = previousSpecialty;

            if ($('specialtyFilter').selectedIndex === -1) {
                $('specialtyFilter').value = '';
            }

            renderMedicines();

        } catch (error) {

            $('medicineBody').innerHTML = `
                <tr>
                    <td >
                        ${esc(error.message)}
                    </td>
                </tr>
            `;

            if (typeof showToast === 'function') {
                showToast(error.message, 'error');
            }
        }
    }

    function renderMedicines() {

        const query = norm($('medicineSearch').value);
        const specialty = $('specialtyFilter').value;
        const status = $('statusFilter').value;

        const filtered = medicines.filter(m => {

            const matchesSearch = norm(
                m.code + ' ' +
                m.name + ' ' +
                m.ingredient
            ).includes(query);

            const matchesSpecialty =
                !specialty ||
                m.specialty_ids.includes(Number(specialty));

            const matchesStatus =
                status === '' ||
                m.active === (status === '1');

            return matchesSearch &&
                   matchesSpecialty &&
                   matchesStatus;
        });

        $('medicineBody').innerHTML = filtered.length
            ? filtered.map(m => {

                const specialtyNames = specialties
                    .filter(s =>
                        m.specialty_ids.includes(s.id)
                    )
                    .map(s => s.name)
                    .join(', ');

                return `
                    <tr>
                        <td>${esc(m.code)}</td>

                        <td>
                            <strong>${esc(m.name)}</strong>
                            <small>${esc(m.ingredient)}</small>
                        </td>

                        <td>${esc(m.unit)}</td>

                        <td>
                            ${Number(m.price) > 0
                                ? money(m.price)
                                : 'Chưa cập nhật'}
                        </td>

                        <td>
                            ${esc(specialtyNames || 'Chưa gán')}
                        </td>

                       
<td>
    <span class="medicine-status ${
        m.active ? 'active' : 'inactive'
    }">
        ${m.active
            ? 'Đang hoạt động'
            : 'Ngừng hoạt động'}
    </span>
</td>

<td>
    <div class="medicine-actions">

        <button type="button"
                class="medicine-action-btn"
                data-action="edit"
                data-id="${Number(m.id)}">
            Sửa
        </button>

        <button type="button"
                class="medicine-action-btn"
                data-action="toggle"
                data-id="${Number(m.id)}">
            ${m.active ? 'Tắt' : 'Bật'}
        </button>

        <button type="button"
                class="medicine-action-btn danger"
                data-action="delete"
                data-id="${Number(m.id)}">
            Xóa
        </button>

    </div>
</td>

</tr>

                `;

            }).join('')
            : `
                <tr>
                    <td >
                        Không tìm thấy thuốc phù hợp.
                    </td>
                </tr>
            `;

        $('medicineCount').textContent =
            `Hiển thị ${filtered.length} / ${medicines.length} thuốc`;
    }

    $('medicineSearch').addEventListener(
        'input', renderMedicines
    );

    $('specialtyFilter').addEventListener(
        'change', renderMedicines
    );

    $('statusFilter').addEventListener(
        'change', renderMedicines
    );

    
function renderMedicineServices(selectedIds = []) {

    const selectedSpecialties = Array.from(
        $('medicineSpecialties')
            .querySelectorAll('input:checked')
    ).map(input => Number(input.value));

    const availableServices = services.filter(s =>
        selectedSpecialties.includes(Number(s.specialty_id))
        && (
            s.status === 'active'
            || selectedIds.includes(Number(s.id))
        )
    );

    $('medicineServices').innerHTML =
        availableServices.map(s => `
            <label>
                <input type="checkbox"
                       value="${Number(s.id)}"
                       ${selectedIds.includes(Number(s.id))
                           ? 'checked' : ''}>

                ${esc(s.name)}
                ${s.status !== 'active'
                    ? ' (Tạm ngừng)' : ''}
            </label>
        `).join('') ||
        '<small>Không có dịch vụ hoạt động phù hợp.</small>';
}


function openMedicineModal(medicine = null) {

    $('medicineForm').reset();
    $('medicineFormError').textContent = '';

    $('medicineModalTitle').textContent =
        medicine ? 'Chỉnh sửa thuốc' : 'Thêm thuốc mới';

    $('medicineId').value = medicine?.id ?? '';
    $('medicineCode').value = medicine?.code ?? '';
    $('medicineName').value = medicine?.name ?? '';
    $('medicineIngredient').value = medicine?.ingredient ?? '';
    $('medicineStrength').value = medicine?.strength ?? '';
    $('medicineUnit').value = medicine?.unit ?? '';
    $('medicinePrice').value = Number(medicine?.price ?? 0);
    $('medicineDescription').value = medicine?.description ?? '';

    $('medicineActive').value =
        medicine?.active ? '1' : '0';

    const selectedIds = medicine?.specialty_ids || [];

    $('medicineSpecialties').innerHTML =
        specialties.map(s => `
            <label>
                <input type="checkbox"
                       value="${Number(s.id)}"
                       ${selectedIds.includes(s.id)
                           ? 'checked' : ''}>
                ${esc(s.name)}
            </label>
        `).join('');

    renderMedicineServices(medicine?.service_ids || []);

    $('medicineModal').showModal();
}


$('medicineSpecialties').addEventListener('change', () => {

    const selectedServices = Array.from(
        $('medicineServices')
            .querySelectorAll('input:checked')
    ).map(input => Number(input.value));

    renderMedicineServices(selectedServices);
});


$('addMedicineBtn').addEventListener('click', () => {
    openMedicineModal();
});


$('closeMedicineModal').addEventListener('click', () => {
    $('medicineModal').close();
});


$('cancelMedicineBtn').addEventListener('click', () => {
    $('medicineModal').close();
});



async function medicineRequest(url, method, data) {

    const options = {
        method: method,
        credentials: 'same-origin',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': $('medicineCsrf').value
        }
    };

    if (data !== undefined) {
        options.body = JSON.stringify(data);
    }

    const response = await fetch(url, options);

    if (response.redirected) {
        throw Error('Vui lòng đăng nhập lại.');
    }

    const result = await response.json();

    if (!response.ok || !result.success) {
        throw Error(
            result.message || 'Thao tác thất bại.'
        );
    }

    return result;
}


function notifyMedicine(message, type = 'success') {

    if (typeof showToast === 'function') {
        showToast(message, type);
    } else {
        alert(message);
    }
}


function selectedMedicineIds(containerId) {

    return Array.from(
        $(containerId).querySelectorAll('input:checked')
    ).map(input => Number(input.value));
}


// ==========================================
// LƯU THUỐC
// ==========================================

$('medicineForm').addEventListener('submit', async event => {

    event.preventDefault();

    const saveBtn = $('saveMedicineBtn');
    const errorBox = $('medicineFormError');

    if (saveBtn.disabled) return;

    errorBox.textContent = '';

    const id = $('medicineId').value;

    const data = {
        code: $('medicineCode').value.trim(),
        name: $('medicineName').value.trim(),
        ingredient: $('medicineIngredient').value.trim(),
        strength: $('medicineStrength').value.trim(),
        unit: $('medicineUnit').value.trim(),
        price: $('medicinePrice').value,
        description: $('medicineDescription').value.trim(),
        active: $('medicineActive').value === '1',
        specialty_ids: selectedMedicineIds(
            'medicineSpecialties'
        ),
        service_ids: selectedMedicineIds(
            'medicineServices'
        )
    };

    saveBtn.disabled = true;
    saveBtn.textContent = 'Đang lưu...';

    try {

        const url = id
            ? `/api/admin/medicines/${id}`
            : '/api/admin/medicines';

        const result = await medicineRequest(
            url,
            id ? 'PUT' : 'POST',
            data
        );

        $('medicineModal').close();

        await loadMedicines();

        notifyMedicine(result.message);

    } catch (error) {

        errorBox.textContent = error.message;

    } finally {

        saveBtn.disabled = false;
        saveBtn.textContent = 'Lưu thuốc';
    }
});


// ==========================================
// SỬA / BẬT TẮT / XÓA THUỐC
// ==========================================

$('medicineBody').addEventListener('click', async event => {

    const btn = event.target.closest(
        'button[data-action]'
    );

    if (!btn || btn.disabled) return;

    const id = Number(btn.dataset.id);
    const action = btn.dataset.action;

    const medicine = medicines.find(m => m.id === id);

    if (!medicine) return;

    if (action === 'edit') {

        openMedicineModal(medicine);
        return;
    }

    if (action === 'toggle') {

        const label = medicine.active
            ? 'ngừng hoạt động'
            : 'bật hoạt động';

        if (!confirm(
            `Bạn có muốn ${label} thuốc "${medicine.name}"?`
        )) return;
    }

    if (action === 'delete') {

        if (!confirm(
            `Bạn có chắc muốn xóa thuốc "${medicine.name}"?`
        )) return;
    }

    btn.disabled = true;

    try {

        let result;

        if (action === 'toggle') {

            result = await medicineRequest(
                `/api/admin/medicines/${id}/status`,
                'PATCH',
                { active: !medicine.active }
            );

        } else if (action === 'delete') {

            result = await medicineRequest(
                `/api/admin/medicines/${id}`,
                'DELETE'
            );

        } else {
            return;
        }

        await loadMedicines();

        notifyMedicine(result.message);

    } catch (error) {

        notifyMedicine(error.message, 'error');

    } finally {

        btn.disabled = false;
    }
});

loadMedicines();

})();



