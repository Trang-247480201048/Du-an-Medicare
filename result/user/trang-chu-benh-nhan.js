

document.addEventListener('DOMContentLoaded', async () => {

  function clearPatientSession() {
    [
      'medicareLoggedIn',
      'medicareUser',
      'medicareLogin',
      'medicareUserInfo',
      'medicarePatient',
      'currentUser',
      'user',
      'medicareLatestBooking'
    ].forEach(key => localStorage.removeItem(key));
  }

  let patient = {};

  // Kiểm tra phiên đăng nhập thực tế từ backend
  try {
    const response = await fetch('/api/auth/me', {
      method: 'GET',
      credentials: 'include',
      cache: 'no-store'
    });

    if (response.status === 401 || response.status === 403) {
      clearPatientSession();
      window.location.replace('dang-nhap.html');
      return;
    }

    if (!response.ok) {
      throw new Error('Không thể kiểm tra phiên đăng nhập.');
    }

    const result = await response.json();

    if (!result.success || !result.user) {
      throw new Error('Thông tin tài khoản không hợp lệ.');
    }

    patient = result.user;

    // Đồng bộ lại thông tin từ backend
    localStorage.setItem('medicareLoggedIn', 'true');
    localStorage.setItem(
      'medicareUser',
      JSON.stringify(patient)
    );
    localStorage.setItem(
      'medicareLogin',
      JSON.stringify(patient)
    );

  } catch (error) {
    console.error('Lỗi kiểm tra phiên đăng nhập:', error);
    alert('Không thể xác minh phiên đăng nhập. Vui lòng thử lại.');
    window.location.replace('dang-nhap.html');
    return;
  }

  const fullName = String(
    patient.fullname ||
    patient.full_name ||
    patient.fullName ||
    patient.ho_ten ||
    patient.hoTen ||
    patient.name ||
    'bạn'
  ).trim();

  const displayName =
    fullName === 'bạn'
      ? 'bạn'
      : fullName.split(/\s+/).slice(-2).join(' ');

  // Hiển thị tên bệnh nhân
  document.getElementById('phGreetingName').textContent =
    displayName;

  document.getElementById('phAccountName').textContent =
    fullName === 'bạn' ? 'Bệnh nhân' : fullName;

  // Tạo chữ viết tắt trên avatar
  document.getElementById('phAvatar').textContent =
    fullName === 'bạn'
      ? 'BN'
      : (
          fullName.split(/\s+/)[0][0] +
          fullName.split(/\s+/).slice(-1)[0][0]
        ).toUpperCase();

  // Menu tài khoản
  const btn = document.getElementById('phAccountBtn');
  const menu = document.getElementById('phAccountMenu');

  btn.addEventListener('click', () => {
    menu.hidden = !menu.hidden;

    btn.setAttribute(
      'aria-expanded',
      String(!menu.hidden)
    );
  });

  // Đóng menu khi nhấn bên ngoài
  document.addEventListener('click', e => {
    if (!e.target.closest('.ph-account')) {
      menu.hidden = true;

      btn.setAttribute('aria-expanded', 'false');
    }
  });

  // Lưu chuyên khoa được chọn cho trang đặt lịch cũ
  document.querySelectorAll('[data-specialty]').forEach(link => {
    link.addEventListener('click', () => {
      localStorage.setItem(
        'selectedSpecialty',
        link.dataset.specialty
      );
    });
  });

// Đăng xuất
document.getElementById('phLogout').addEventListener(
    'click',
    async () => {
        if (!confirm('Bạn có chắc chắn muốn đăng xuất?')) {
            return;
        }

        const logoutBtn = document.getElementById('phLogout');
        logoutBtn.disabled = true;

        try {
            const response = await fetch('/api/auth/logout', {
                method: 'POST',
                credentials: 'same-origin',
                cache: 'no-store'
            });

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.message || 'Đăng xuất thất bại.'
                );
            }

            clearPatientSession();

            window.location.replace('trang-chu.html');

        } catch (error) {
            console.error('Lỗi đăng xuất:', error);
            alert('Không thể đăng xuất. Vui lòng thử lại.');
        } finally {
            logoutBtn.disabled = false;
        }
    }
);

});
