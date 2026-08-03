export default function SkeletonLoader({ type = 'card', count = 1 }) {
  const renderSkeleton = () => {
    switch (type) {
      case 'card':
        return <div className="skeleton skeleton-card" />;
      case 'text':
        return <div className="skeleton skeleton-text" />;
      case 'text-large':
        return <div className="skeleton skeleton-text large" />;
      case 'list':
        return (
          <div className="skeleton-list">
            <div className="skeleton skeleton-text" />
            <div className="skeleton skeleton-text" />
            <div className="skeleton skeleton-text" />
          </div>
        );
      default:
        return <div className="skeleton skeleton-card" />;
    }
  };

  return (
    <div className="skeleton-wrapper">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i}>{renderSkeleton()}</div>
      ))}
    </div>
  );
}
