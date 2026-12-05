interface UserAvatarProps {
  username: string
  avatar: string | null
  // Size and text size, for example "h-24 w-24 text-4xl".
  className?: string
}

export const UserAvatar = ({ username, avatar, className = 'h-10 w-10' }: UserAvatarProps) => {
  if (avatar) {
    return (
      <img
        src={avatar}
        alt={`Zdjęcie użytkownika ${username}`}
        className={`shrink-0 rounded-full border border-[#D5C5B2] object-cover ${className}`}
      />
    )
  }

  return (
    <div
      aria-hidden="true"
      className={`flex shrink-0 items-center justify-center rounded-full bg-[#6B4423] font-bold text-[#FAF6F0] ${className}`}
    >
      {username.charAt(0).toUpperCase()}
    </div>
  )
}
