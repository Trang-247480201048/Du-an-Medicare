
document.addEventListener('DOMContentLoaded', async () => {
  const API_BASE = '/api';
  try {
    const user = await PatientAuth.requireUser();
    if (!user) return;
} catch (error) {
    console.error('Lỗi xác thực:', error);
    alert('Không thể xác minh phiên đăng nhập.');
    return;
}

  const $ = id => document.getElementById(id);
  let savedUser = null;
  let savedProfile = {};

  const setValue = (id, value) => {
    if ($(id)) $(id).value = value ?? '';
  };

  const setText = (id, value) => {
    if ($(id)) {
      $(id).textContent = value || 'Chưa cập nhật';
    }
  };

  const get = (obj, keys, fallback = '') => {
    for (const key of keys) {
      if (
        obj?.[key] !== undefined &&
        obj?.[key] !== null &&
        String(obj[key]).trim()
      ) {
        return String(obj[key]).trim();
      }
    }
    return fallback;
  };

  function showMessage(id, message, error = false) {
    const element = $(id);
    if (!element) return;

    element.textContent = message;
    element.classList.add('show');

    element.style.background = error
      ? '#ffebee'
      : '#e8f5e9';

    element.style.color = error
      ? '#c62828'
      : '#2e7d32';
  }

  function initials(name) {
    const parts = String(name || '')
      .trim()
      .split(/\s+/)
      .filter(Boolean);

    if (!parts.length) return '?';

    return (
      parts.length > 1
        ? parts[0][0] + parts[parts.length - 1][0]
        : parts[0][0]
    ).toUpperCase();
  }

  function prettyDate(date) {
    if (!date) return 'Chưa cập nhật';

    const match = String(date).match(
      /^(\d{4})-(\d{2})-(\d{2})/
    );

    return match
      ? `${match[3]}/${match[2]}/${match[1]}`
      : String(date);
  }

  // Đọc thông tin bổ sung đã lưu trên trình duyệt
  function storedProfile() {
  return savedProfile;
}

  // Hiển thị hồ sơ
  function refreshProfile() {
    const profile = storedProfile();

    const name =
      profile.name ||
      savedUser?.fullname ||
      '';

    const birthday =
      profile.birthday ||
      savedUser?.birthday ||
      '';

    const phone =
      profile.phone ||
      savedUser?.phone ||
      '';

    setText('displayName', name);
    setText('viewName', name);
    setText('viewBirthday', prettyDate(birthday));
    setText('viewGender', profile.gender);
    setText('viewPhone', phone);
    setText('viewEmail', savedUser?.email);
    setText('viewAddress', profile.address);
    setText(
      'viewMedicalHistory',
      profile.medicalHistory
    );

    if ($('avatar')) {
      $('avatar').textContent = initials(name);
    }

    if ($('headerAvatar')) {
      $('headerAvatar').textContent = initials(name);
    }

    if ($('headerName')) {
      $('headerName').textContent =
        name || 'Bệnh nhân';
    }

    setValue(
      'username',
      savedUser?.email || savedUser?.phone
    );

    setValue('accountEmail', savedUser?.email);
    setValue('accountPhone', savedUser?.phone);

    setValue('patientName', name);
    setValue(
      'patientBirthday',
      String(birthday).slice(0, 10)
    );
    setValue('patientPhone', phone);
    setValue('gender', profile.gender);
    setValue('address', profile.address);
    setValue(
      'medicalHistory',
      profile.medicalHistory
    );
  }

  // Mở form chỉnh sửa hồ sơ
  $('editProfileBtn')?.addEventListener(
    'click',
    () => {
      $('editPanel').hidden = false;

      $('editPanel').scrollIntoView({
        behavior: 'smooth',
        block: 'start'
      });
    }
  );

  // Đóng form chỉnh sửa
  $('closeEditBtn')?.addEventListener(
    'click',
    () => {
      $('editPanel').hidden = true;
    }
  );

    // Lưu hồ sơ sức khỏe vào SQL Server
  $('updateProfileBtn')?.addEventListener(
    'click',
    async () => {
      if (!savedUser) {
        showMessage(
          'profileEditMessage',
          'Vui lòng đăng nhập lại.',
          true
        );
        return;
      }

      const profile = {
        name: $('patientName').value.trim(),
        birthday: $('patientBirthday').value,
        gender: $('gender').value,
        address: $('address').value.trim(),
        medicalHistory:
          $('medicalHistory').value.trim()
      };

      if (!profile.name || !profile.birthday) {
        showMessage(
          'profileEditMessage',
          'Vui lòng nhập họ tên và ngày sinh.',
          true
        );
        return;
      }

      const button = $('updateProfileBtn');

      button.disabled = true;
      button.textContent = 'Đang lưu...';

      try {
        const response = await fetch(
          `${API_BASE}/my-profile`,
          {
            method: 'PUT',
            credentials: 'same-origin',
            headers: {
              'Content-Type': 'application/json'
            },
            body: JSON.stringify(profile)
          }
        );

        const result = await response.json();

        if (!response.ok || !result.success) {
          throw new Error(
            result.message || 'Không thể lưu hồ sơ.'
          );
        }

        // Lấy lại dữ liệu mới nhất từ SQL Server
        const reload = await fetch(
          `${API_BASE}/my-profile`,
          {
            credentials: 'same-origin',
            cache: 'no-store'
          }
        );

        const updated = await reload.json();

        if (
          !reload.ok ||
          !updated.success ||
          !updated.profile
        ) {
          throw new Error(
            'Đã lưu nhưng chưa tải lại được hồ sơ.'
          );
        }

        savedProfile = updated.profile;

        savedUser = {
          id: savedProfile.account_id,
          fullname: savedProfile.name,
          phone: savedProfile.phone,
          email: savedProfile.email,
          birthday: savedProfile.birthday
        };

        refreshProfile();

        showMessage(
          'profileEditMessage',
          'Đã lưu hồ sơ sức khỏe thành công.'
        );

        showMessage(
          'profileMessage',
          'Thông tin hồ sơ đã được cập nhật.'
        );

      } catch (error) {
        console.error('Lỗi lưu hồ sơ:', error);

        showMessage(
          'profileEditMessage',
          error.message || 'Không thể lưu hồ sơ.',
          true
        );

      } finally {
        button.disabled = false;
        button.textContent = 'Lưu hồ sơ';
      }
    }
  );

    // Chưa hỗ trợ thay đổi thông tin đăng nhập
  $('updateAccountBtn')?.addEventListener(
    'click',
    () => {
      showMessage(
        'accountMessage',
        'Chức năng thay đổi email và số điện thoại đăng nhập chưa được hỗ trợ.',
        true
      );
    }
  );

// Đăng xuất qua bộ xác thực chung
$('logoutBtn')?.addEventListener(
    'click',
    async event => {
        event.preventDefault();

        if (!confirm('Bạn có chắc chắn muốn đăng xuất?')) {
            return;
        }

        try {
            await PatientAuth.logout();
        } catch (error) {
            console.error(error);
            alert('Không thể đăng xuất.');
        }
    }
);

  // Lấy lịch khám đã hoàn thành từ backend
  async function loadCompletedAppointments() {
    const box = $('medicalHistoryList');

    if (!box) return;

    if (!savedUser?.phone) {
      box.textContent =
        'Chưa có số điện thoại tài khoản để tra cứu lịch khám.';
      return;
    }

    try {
      const url =
        `${API_BASE}/my-appointments?phone=` +
        encodeURIComponent(savedUser.phone);

      const response = await fetch(url, {
        credentials: 'include',
        headers: {
          Accept: 'application/json'
        },
        cache: 'no-store'
      });

      if (!response.ok) {
        throw new Error(
          `HTTP ${response.status}`
        );
      }

      const data = await response.json();

      if (data.success === false) {
        throw new Error(
          data.message || 'Không lấy được lịch khám'
        );
      }

      const items = Array.isArray(data.appointments)
        ? data.appointments
        : [];

      // Chỉ lấy lịch đã hoàn tất
      const completed = items
        .filter(booking => {
          const status = get(
            booking,
            [
              'status',
              'TrangThai',
              'trang_thai'
            ]
          );

          return /hoàn thành|hoàn tất|đã khám|completed|done/i
            .test(status);
        })
        .slice(0, 4);

      box.replaceChildren();

      if (!completed.length) {
        const message =
          document.createElement('p');

        message.className = 'muted';

        message.textContent =
          'Chưa có lịch khám hoàn thành được ghi nhận.';

        box.append(message);
        return;
      }

      completed.forEach(booking => {
        const date = get(
          booking,
          [
            'date',
            'appointmentDate',
            'NgayKham',
            'ngay_kham'
          ]
        );

        const match = date.match(
          /^(\d{4})-(\d{2})-(\d{2})/
        );

        const day = match ? match[3] : '--';
        const month = match
          ? `Th${match[2]}`
          : '';

        const card =
          document.createElement('div');

        card.className = 'history-item';

        // Ngày khám
        const dateElement =
          document.createElement('div');

        dateElement.className = 'history-date';

        const dayElement =
          document.createElement('strong');

        dayElement.textContent = day;

        const monthElement =
          document.createElement('small');

        monthElement.textContent = month;

        dateElement.append(
          dayElement,
          monthElement
        );

        // Thông tin khám
        const info =
          document.createElement('div');

        info.className = 'history-info';

        const title =
          document.createElement('strong');

        title.textContent = get(
          booking,
          [
            'specialty',
            'specialtyName',
            'ChuyenKhoa',
            'ten_chuyen_khoa'
          ],
          'Lịch khám'
        );

        const doctor =
          document.createElement('small');

        doctor.textContent = get(
          booking,
          [
            'doctor',
            'doctorName',
            'BacSi',
            'ten_bac_si'
          ],
          'Bác sĩ chưa cập nhật'
        );

        info.append(title, doctor);

        // Trạng thái
        const status =
          document.createElement('span');

        status.className = 'status-complete';
        status.textContent = 'Hoàn thành';

        card.append(
          dateElement,
          info,
          status
        );

        box.append(card);
      });

    } catch (error) {
      console.error(
        'Lỗi lịch sử khám:',
        error
      );

      box.textContent =
        'Chưa thể tải lịch sử khám. Hãy kiểm tra kết nối backend và API lịch hẹn.';
    }
  }
  // Tai don thuoc cua benh nhan
  async function loadPrescriptions() {
    const box = $('prescriptionList');
    if (!box) return;

    const esc = value =>
      String(value ?? '').replace(/[&<>"']/g, c => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;'
      }[c]));

    const money = value =>
      Number(value || 0).toLocaleString('vi-VN', {
        maximumFractionDigits: 0
      }) + ' đ';

    try {
      const response = await fetch(
        `${API_BASE}/my-medical-records`,
        {
          credentials: 'include',
          cache: 'no-store'
        }
      );

      const data = await response.json();

      if (!response.ok || !data.success) {
        throw new Error(
          data.message || 'Không thể tải đơn thuốc.'
        );
      }

      const records = data.records || [];

      const prescriptions = records.flatMap(record =>
        (record.prescriptions || []).map(rx => ({
          ...rx,
          record
        }))
      );

      if (!prescriptions.length) {
        box.innerHTML = `
          <div class="prescription-empty">
            <span class="empty-icon">
              <i data-lucide="clipboard-list"></i>
            </span>
            <h3>Chưa có đơn thuốc</h3>
            <p>Đơn thuốc sẽ xuất hiện sau khi bác sĩ kê đơn.</p>
          </div>
        `;

        window.lucide?.createIcons();
        return;
      }

      box.innerHTML = prescriptions.map(rx => `
        <article class="patient-rx">

          <div class="patient-rx-header">
            <strong>
              Đơn thuốc #${esc(rx.id)}
            </strong>
            <span>${esc(prettyDate(rx.date))}</span>
          </div>

          <div class="patient-rx-meta">
            ${esc(rx.record.appointment_code)}
            · ${esc(rx.record.doctor)}
            · ${esc(rx.record.specialty)}
          </div>

          <div class="patient-rx-diagnosis">
            <strong>Chẩn đoán:</strong>
            ${esc(rx.record.diagnosis || 'Chưa ghi nhận')}
          </div>

          ${(rx.items || []).map(item => `
            <div class="patient-rx-item">
              <h4>${esc(item.name)}</h4>

              <p>
                <b>Số lượng:</b>
                ${esc(item.quantity)} ${esc(item.unit)}
              </p>

              <p>
                <b>Liều dùng:</b>
                ${esc(item.dosage)}
              </p>

              <p>
                <b>Cách dùng:</b>
                ${esc(item.usage)}
              </p>

              <p>
                <b>Số ngày dùng:</b>
                ${esc(item.days ?? 'Không ghi')}
              </p>

              <p>
                <b>Hướng dẫn:</b>
                ${esc(item.instruction || 'Không có')}
              </p>

              <div class="patient-rx-price">
                <span>
                  Đơn giá: ${money(item.price)}
                </span>
                <strong>${money(item.amount)}</strong>
              </div>
            </div>
          `).join('')}

          <div class="patient-rx-advice">
            <strong>Lời dặn của bác sĩ</strong>
            <p>${esc(rx.advice || 'Không có')}</p>
          </div>

          <div class="patient-rx-total">
            <strong>Tổng tiền thuốc</strong>
            <strong>${money(rx.total)}</strong>
          </div>

        </article>
      `).join('');

    } catch (error) {
      console.error('Lỗi tải đơn thuốc:', error);
      box.textContent = error.message ||
        'Không thể tải đơn thuốc.';
    }
  }
    // Lấy hồ sơ từ SQL Server theo tài khoản đang đăng nhập
  try {
    const response = await fetch(
      `${API_BASE}/my-profile`,
      {
        method: 'GET',
        credentials: 'include',
        cache: 'no-store'
      }
    );

    const result = await response.json();

    if (
      !response.ok ||
      !result.success ||
      !result.profile
    ) {
      throw new Error(
        result.message || 'Không tải được hồ sơ.'
      );
    }

    const profile = result.profile;

    savedProfile = profile;

    savedUser = {
      id: profile.account_id,
      fullname: profile.name || '',
      phone: profile.phone || '',
      email: profile.email || '',
      birthday: profile.birthday || ''
    };

    // Xóa dữ liệu hồ sơ cũ dùng chung
    localStorage.removeItem('medicareProfile');

    refreshProfile();

    await loadCompletedAppointments();
    await loadPrescriptions();

  } catch (error) {
    console.error(
      'Lỗi lấy thông tin hồ sơ:',
      error
    );

    setText(
      'displayName',
      'Chưa tải được hồ sơ'
    );

    showMessage(
      'profileMessage',
      error.message ||
        'Không kết nối được backend tại cổng 5000.',
      true
    );

    if ($('medicalHistoryList')) {
      $('medicalHistoryList').textContent =
        'Chưa thể tải lịch sử khám khi chưa xác thực tài khoản.';
    }
  }

  if (window.lucide) {
    window.lucide.createIcons();
  }
});
