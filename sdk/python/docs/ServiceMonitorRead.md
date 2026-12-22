# ServiceMonitorRead

A monitor linked to a service, with its live check signal.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**id** | **int** |  | 
**is_active** | **bool** |  | 
**last_checked_at** | **datetime** |  | 
**last_status** | **str** |  | 
**name** | **str** |  | 
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.service_monitor_read import ServiceMonitorRead

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceMonitorRead from a JSON string
service_monitor_read_instance = ServiceMonitorRead.from_json(json)
# print the JSON string representation of the object
print(ServiceMonitorRead.to_json())

# convert the object into a dict
service_monitor_read_dict = service_monitor_read_instance.to_dict()
# create an instance of ServiceMonitorRead from a dict
service_monitor_read_from_dict = ServiceMonitorRead.from_dict(service_monitor_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


