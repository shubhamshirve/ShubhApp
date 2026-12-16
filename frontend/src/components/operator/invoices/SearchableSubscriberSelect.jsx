import { useState, useEffect } from "react";
import { toast } from "sonner";
import { Button } from "../../ui/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "../../ui/command";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "../../ui/popover";
import { ChevronsUpDown, Check, Loader2 } from "lucide-react";

export const isSubscriberSuspended = (sub) => {
  const status = String(sub?.status || "").toLowerCase();
  return status === "inactive" || status === "suspended";
};

export const formatSubscriberName = (sub) => {
  if (!sub) return "";
  return isSubscriberSuspended(sub) ? `${sub.name} (Suspended)` : sub.name;
};

export const SearchableSubscriberSelect = ({ value, onSelect, authAxios, subscribers = [], fallbackName = "" }) => {
  const [open, setOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [selectedSubscriber, setSelectedSubscriber] = useState(null);

  // Debounced search
  useEffect(() => {
    if (!open) return;
    
    const timeoutId = setTimeout(() => {
      searchSubscribers(searchQuery);
    }, 300);
    
    return () => clearTimeout(timeoutId);
  }, [searchQuery, open]);

  // Load selected subscriber details when value changes
  useEffect(() => {
    if (!value) {
      setSelectedSubscriber(null);
      return;
    }
    if (selectedSubscriber && selectedSubscriber.id === value) return;
    const localMatch = subscribers.find((s) => s.id === value);
    if (localMatch) {
      setSelectedSubscriber(localMatch);
      return;
    }
    let cancelled = false;
    setSelectedSubscriber(null);
    authAxios.get(`/operator/subscribers/${value}`)
      .then((res) => {
        if (!cancelled && res.data) {
          setSelectedSubscriber(res.data);
        }
      })
      .catch(() => {
        // Fallback to search endpoint if direct lookup fails
        authAxios.get(`/operator/subscribers/search?q=${encodeURIComponent(fallbackName || "")}&limit=100`)
          .then((res) => {
            if (cancelled) return;
            const found = res.data.find((s) => s.id === value);
            if (found) setSelectedSubscriber(found);
          })
          .catch((err) => console.error("Failed to load subscriber", err));
      });
    return () => {
      cancelled = true;
    };
  }, [value, subscribers, fallbackName]);

  const searchSubscribers = async (query) => {
    setSearching(true);
    try {
      const response = await authAxios.get(`/operator/subscribers/search?q=${encodeURIComponent(query)}&limit=50`);
      setSearchResults(response.data);
    } catch (error) {
      console.error("Failed to search subscribers", error);
      toast.error("Failed to search subscribers");
    } finally {
      setSearching(false);
    }
  };

  const handleSelect = (subscriber) => {
    setSelectedSubscriber(subscriber);
    onSelect(subscriber.id);
    setOpen(false);
  };

  const displaySubscriberLabel = selectedSubscriber
    ? `${formatSubscriberName(selectedSubscriber)}${selectedSubscriber.whatsapp_number ? ` - ${selectedSubscriber.whatsapp_number}` : ""}`
    : value && fallbackName
    ? fallbackName
    : null;

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          role="combobox"
          aria-expanded={open}
          className="w-full justify-between bg-white"
          data-testid="invoice-subscriber-select"
        >
          {displaySubscriberLabel ? (
            <span className="truncate">{displaySubscriberLabel}</span>
          ) : (
            <span className="text-muted-foreground">Select subscriber...</span>
          )}
          <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-[min(400px,calc(100vw-2rem))] p-0 z-[100]" align="start">
        <Command shouldFilter={false}>
          <CommandInput 
            placeholder="Search by name, phone, email..." 
            value={searchQuery}
            onValueChange={setSearchQuery}
          />
          <CommandList>
            {searching ? (
              <div className="py-6 text-center text-sm">
                <Loader2 className="h-4 w-4 animate-spin mx-auto" />
              </div>
            ) : searchResults.length === 0 ? (
              <CommandEmpty>No subscribers found.</CommandEmpty>
            ) : (
              <CommandGroup>
                {searchResults.map((subscriber) => (
                  <CommandItem
                    key={subscriber.id}
                    value={subscriber.id}
                    onSelect={() => handleSelect(subscriber)}
                    className="cursor-pointer"
                  >
                    <Check
                      className={`mr-2 h-4 w-4 ${
                        value === subscriber.id ? "opacity-100" : "opacity-0"
                      }`}
                    />
                    <div className="flex flex-col">
                      <span className="font-medium">
                        {subscriber.name}
                        {isSubscriberSuspended(subscriber) && (
                          <span className="text-red-600 ml-1">(Suspended)</span>
                        )}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {subscriber.whatsapp_number}
                        {subscriber.email && ` • ${subscriber.email}`}
                      </span>
                    </div>
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
};
