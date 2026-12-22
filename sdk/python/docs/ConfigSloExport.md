# ConfigSloExport

One SLO in portable form — references its monitor by name.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**burn_rate_threshold** | **float** |  | 
**monitor** | **str** |  | 
**name** | **str** |  | 
**target_pct** | **float** |  | 
**window_days** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.config_slo_export import ConfigSloExport

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigSloExport from a JSON string
config_slo_export_instance = ConfigSloExport.from_json(json)
# print the JSON string representation of the object
print(ConfigSloExport.to_json())

# convert the object into a dict
config_slo_export_dict = config_slo_export_instance.to_dict()
# create an instance of ConfigSloExport from a dict
config_slo_export_from_dict = ConfigSloExport.from_dict(config_slo_export_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


