# ConfigSloImport

One SLO in an import payload — ``monitor`` names the monitor to attach to.  Same bounds as SloTargetCreateRequest; the monitor is resolved by name within the org (payload monitors first, then existing rows).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**burn_rate_threshold** | **float** |  | [optional] [default to 2.0]
**monitor** | **str** |  | 
**name** | **str** |  | 
**target_pct** | **float** |  | 
**window_days** | **int** |  | [optional] [default to 30]

## Example

```python
from pulsegrid_sdk.models.config_slo_import import ConfigSloImport

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigSloImport from a JSON string
config_slo_import_instance = ConfigSloImport.from_json(json)
# print the JSON string representation of the object
print(ConfigSloImport.to_json())

# convert the object into a dict
config_slo_import_dict = config_slo_import_instance.to_dict()
# create an instance of ConfigSloImport from a dict
config_slo_import_from_dict = ConfigSloImport.from_dict(config_slo_import_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


