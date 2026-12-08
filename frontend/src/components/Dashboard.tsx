import React, { useEffect, useState } from "react";
import { useAuth } from "../contexts/AuthContext.new";
import { SecureAPI } from "../lib/secureApi";
import { RevenueSummary } from "./RevenueSummary";

interface DashboardProperty {
  id: string;
  name: string;
  timezone: string;
}

const Dashboard: React.FC = () => {
  const { user } = useAuth();
  const [properties, setProperties] = useState<DashboardProperty[]>([]);
  const [selectedProperty, setSelectedProperty] = useState("");
  const [loadingProperties, setLoadingProperties] = useState(true);
  const [propertiesError, setPropertiesError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    const loadProperties = async () => {
      setLoadingProperties(true);
      setPropertiesError(null);
      try {
        const response = await SecureAPI.getDashboardProperties();
        if (cancelled) return;
        const list = response.properties || [];
        setProperties(list);
        setSelectedProperty(list.length > 0 ? list[0].id : "");
      } catch (err) {
        if (cancelled) return;
        console.error("Failed to load properties:", err);
        setProperties([]);
        setSelectedProperty("");
        setPropertiesError("Failed to load your properties");
      } finally {
        if (!cancelled) {
          setLoadingProperties(false);
        }
      }
    };

    loadProperties();

    return () => {
      cancelled = true;
    };
  }, [user?.id]);

  return (
    <div className="p-4 lg:p-6 min-h-full">
      <div className="max-w-7xl mx-auto">
        <h1 className="text-2xl font-bold mb-6 text-gray-900">
          Property Management Dashboard
        </h1>

        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4 lg:p-6">
          <div className="mb-6">
            <div className="flex flex-col sm:flex-row sm:justify-between sm:items-start gap-4">
              <div>
                <h2 className="text-lg lg:text-xl font-medium text-gray-900 mb-2">
                  Revenue Overview
                </h2>
                <p className="text-sm lg:text-base text-gray-600">
                  Monthly performance insights for your properties
                </p>
              </div>

              {/* Property Selector */}
              <div className="flex flex-col sm:items-end">
                <label
                  htmlFor="property-select"
                  className="text-xs font-medium text-gray-700 mb-1"
                >
                  Select Property
                </label>
                <select
                  id="property-select"
                  value={selectedProperty}
                  disabled={loadingProperties || properties.length === 0}
                  onChange={(e) => setSelectedProperty(e.target.value)}
                  className="block w-full sm:w-auto min-w-[200px] px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500 text-sm disabled:bg-gray-100"
                >
                  {loadingProperties && (
                    <option value="">Loading properties...</option>
                  )}
                  {!loadingProperties && properties.length === 0 && (
                    <option value="">No properties available</option>
                  )}
                  {properties.map((property) => (
                    <option key={property.id} value={property.id}>
                      {property.name} ({property.timezone})
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>

          <div className="space-y-6">
            {propertiesError && (
              <div className="p-4 text-red-600 bg-red-50 rounded-lg text-sm">
                {propertiesError}
              </div>
            )}
            {selectedProperty && (
              <RevenueSummary
                key={`${user?.id ?? "anon"}-${selectedProperty}`}
                propertyId={selectedProperty}
              />
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default Dashboard;
