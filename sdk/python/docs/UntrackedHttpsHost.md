# UntrackedHttpsHost

An https monitor host with no `tracked_certificates` row — a discovery hint for the copilot, never auto-inserted.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**hostname** | **str** |  | 
**monitor_count** | **int** |  | 
**port** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.untracked_https_host import UntrackedHttpsHost

# TODO update the JSON string below
json = "{}"
# create an instance of UntrackedHttpsHost from a JSON string
untracked_https_host_instance = UntrackedHttpsHost.from_json(json)
# print the JSON string representation of the object
print(UntrackedHttpsHost.to_json())

# convert the object into a dict
untracked_https_host_dict = untracked_https_host_instance.to_dict()
# create an instance of UntrackedHttpsHost from a dict
untracked_https_host_from_dict = UntrackedHttpsHost.from_dict(untracked_https_host_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


