import { cn } from "../../lib/utils";

const StatCard = ({ title, value, icon: Icon, description, className }) => {
  return (
    <div className={cn("rounded-2xl border bg-card text-card-foreground shadow-sm", className)}>
      <div className="p-6 flex flex-row items-center justify-between space-y-0 pb-2">
        <h3 className="tracking-tight text-sm font-medium text-muted-foreground">
          {title}
        </h3>
        {Icon && <Icon className="h-4 w-4 text-muted-foreground" />}
      </div>
      <div className="p-6 pt-0">
        <div className="text-2xl font-bold">{value}</div>
        {description && (
          <p className="text-xs text-muted-foreground mt-1">
            {description}
          </p>
        )}
      </div>
    </div>
  );
};

export default StatCard;
