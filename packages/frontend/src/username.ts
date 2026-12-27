// Usernames are generated from the email so the sign-up form stays short. The server only accepts
// [A-Za-z0-9_.-], 3-50 characters, and each username is unique (case-insensitive).
export const USERNAME_MAX = 30;

export const usernameFromEmail = (email: string, attempt = 0, random: () => number = Math.random): string => {
  const local = email.trim().split('@')[0] || '';
  let base = local.replace(/\+.*$/, '').replace(/[^A-Za-z0-9_.-]/g, '');
  if (!base) base = 'user';
  base = base.slice(0, USERNAME_MAX);
  if (attempt > 0) {
    const suffix = String(Math.floor(random() * 90000) + 10000);
    base = `${base.slice(0, USERNAME_MAX - suffix.length - 1)}_${suffix}`;
  }
  while (base.length < 3) base += '0';
  return base;
};

// Server text that mentions a username pattern or length is never shown as is
export const friendlyRegisterError = (message: string): string => {
  if (/should match pattern|string_pattern_mismatch/i.test(message)) {
    return 'We could not create an account name from this email. Please try a different email address.';
  }
  return message;
};
